"""Keep the identity and the place of withdrawn claims, and delete their content from the database.

A receipt is written before the archive withdraws a capture. The tombstone of the capture activates
it, at once and in every rebuild. A rebuild cannot replay the capture, so the live database loses the
same rows at the withdrawal: every reader then sees the same, without a rule of its own. Only the sweep
deletes, as an administrator. A load leaves out what cites a withdrawn capture before it writes.
"""

from collections import defaultdict
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from itertools import batched
from typing import Literal

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.archive.catalog import is_withdrawn
from kn.archive.purges import is_purged
from kn.archive.rules import read_rules
from kn.engine.claim_renewals import renew
from kn.engine.withdrawal_receipts import EMPTIED, ClaimWithdrawal, persist, receipts, receipts_lock
from kn.evidence.availability import TOMBSTONED, ClaimEvidenceStatus
from kn.evidence.model import Claim, Confirmation, Evidence
from kn.evidence.read import lookup, related_claims
from kn.evidence.records import Record, json_object
from kn.evidence.store import evidence_tables
from kn.evidence.withdrawn import WithdrawnClaim
from kn.identity.state import State
from kn.identity.tracking.stored import Slot
from kn.review.deleted_rows import forget_evidence
from kn.semantic.classification import tag_table

_LOOKUP_BATCH = 500
NO_CONDITIONS = json_object({})
# The KN ID and field of a fact.
type Place = tuple[str, str]
# What decides whether a new claim states purged content again. A run asks the purges. A sweep that
# loads a kept copy leaves out what the loaded copy did. A rebuild only follows the receipts.
type Decision = Literal["by_purge", "as_withheld", "as_recorded"]


def preserve(connection: Connection, archive: Archive, captures: tuple[str, ...]) -> None:
    """Journal only identifiers while the sweep holds the affected archive source lock."""
    with receipts_lock(archive.root):
        for group in batched(captures, _LOOKUP_BATCH):
            for receipt in _matching(connection, group):
                persist(archive.root, receipt)


def _matching(connection: Connection, captures: tuple[str, ...]) -> Iterator[ClaimWithdrawal]:
    tables = evidence_tables()
    claim, evidence = tables["claims"], tables["evidence_records"]
    copied = ClaimWithdrawal.model_fields.keys() - {"version", "archive_record_id", "conditional"}
    copied -= {"withheld_at"}
    query = (
        sa.select(
            *(claim.c[name] for name in sorted(copied)),
            sa.or_(claim.c.change_kind == EMPTIED, claim.c.conditions_json != NO_CONDITIONS).label(
                "conditional"
            ),
            evidence.c.archive_record_id,
        )
        .join(evidence, evidence.c.evidence_id == claim.c.evidence_id)
        .where(evidence.c.archive_record_id.in_(captures))
    )
    for row in connection.execute(query).mappings():
        yield ClaimWithdrawal(version=1, **row)


@dataclass(frozen=True)
class Withdrawn:
    """What a load asks the archive about withdrawn captures. No sweep can run beside a load."""

    archive: Archive
    decision: Decision = "as_recorded"
    known: dict[str, bool] = field(default_factory=dict)
    purged: dict[str, bool] = field(default_factory=dict)
    readmitted: dict[str, bool] = field(default_factory=dict)
    withheld: set[tuple[str, Slot]] = field(default_factory=set)

    def __post_init__(self) -> None:
        if self.decision == "as_withheld":
            self.withheld.update(
                (item.archive_record_id, (item.record_id, item.field_id, item.source_item_key))
                for item, _ in receipts(self.archive)
                if item.withheld_at is not None
            )

    def is_withdrawn(self, archive_record_id: str) -> bool:
        if archive_record_id not in self.known:
            self.known[archive_record_id] = is_withdrawn(self.archive.root, archive_record_id, None)
        return self.known[archive_record_id]

    def bars(self, purged_record_id: str, archive_record_id: str, slot: Slot) -> bool:
        if self.decision == "as_withheld":
            held = (purged_record_id, slot) in self.withheld
            return held and not self._is_readmitted(archive_record_id)
        if self.decision == "as_recorded" or not self.is_withdrawn(purged_record_id):
            return False
        if purged_record_id not in self.purged:
            self.purged[purged_record_id] = is_purged(self.archive.root, purged_record_id)
        return self.purged[purged_record_id] and not self._is_readmitted(archive_record_id)

    def _is_readmitted(self, archive_record_id: str) -> bool:
        if archive_record_id not in self.readmitted:
            capture = self.archive.metadata(archive_record_id)
            scope = capture.retention.deletion_scope
            rules = read_rules(self.archive.root)
            self.readmitted[archive_record_id] = rules.readmits(scope, capture.fetched_at)
        return self.readmitted[archive_record_id]

    def leave_out(
        self, connection: Connection, rows: Sequence[Record], withheld: Collection[str] = ()
    ) -> Sequence[Record]:
        """Record new claims that stay out, and return the rows to write.

        A newer version empties a value that arrives late, and its own page can be gone by then. Its
        claim keeps a receipt and a place, as if the capture had been withdrawn after it. A `withheld`
        claim states purged content again and gets the same. A rebuild finds its receipt.
        """
        left = _citing_withdrawn(self.archive, rows)
        gone = left.keys() | _ended(connection, rows)
        stones = (
            {stone.record_id: stone.withdrawn_at for stone in self.archive.tombstones()}
            if left
            else {}
        )
        kept: list[tuple[ClaimWithdrawal, datetime]] = []
        for row in rows:
            if not isinstance(row, Claim):
                continue
            if row.key in left:
                receipt = ClaimWithdrawal.of(row, left[row.key])
                kept.append((receipt, stones[receipt.archive_record_id]))
            elif row.key in withheld:
                at = row.recorded_at
                capture = str(row.evidence.archive_record_id)
                kept.append((ClaimWithdrawal.of(row, capture, withheld_at=at), at))
        if kept:
            with receipts_lock(self.archive.root):
                for receipt, _ in kept:
                    persist(self.archive.root, receipt)
            _restore(connection, kept)
        gone |= {receipt.claim_key for receipt, _ in kept}
        return tuple(row for row in rows if row.key not in gone)


def _ended(connection: Connection, rows: Sequence[Record]) -> set[str]:
    """The claims among the rows that a receipt already ended."""
    keys = {row.key for row in rows if isinstance(row, Claim)}
    status = evidence_tables()[ClaimEvidenceStatus.TABLE]
    found = lookup(connection, status, status.c.claim_key, keys)
    return {row["claim_key"] for row in found if row["status"] == TOMBSTONED}


def _citing_withdrawn(archive: Archive, rows: Sequence[Record]) -> dict[str, str]:
    """The withdrawn capture of each claim and confirmation that cites one, by row key."""
    cited = {
        row.key: row.evidence.archive_record_id
        for row in rows
        if isinstance(row, Claim | Confirmation) and row.evidence.archive_record_id is not None
    }
    gone = {key for key in set(cited.values()) if is_withdrawn(archive.root, key, None)}
    return {row: capture for row, capture in cited.items() if capture in gone}


@dataclass(frozen=True)
class Changes:
    """What a withdrawal changes: claims, the facts that they can shape and their source records."""

    claims: int
    places: set[Place]
    records: set[str]


def withdraw(connection: Connection, archive: Archive, state: State) -> Changes:
    """Bring the database to the state of the archive.

    The evidence tells what is left to do, so an interrupted sweep is completed, and a second one
    changes nothing.
    """
    changed = project(connection, archive)
    return Changes(len(changed), *_delete_content(connection, archive, state))


def _delete_content(
    connection: Connection, archive: Archive, state: State
) -> tuple[set[Place], set[str]]:
    """Delete what cites a withdrawn capture. Return the facts and the records of its claims.

    A value that a kept capture repeats stays, with the evidence of that capture.
    """
    tables = evidence_tables()
    evidence, claims = tables[Evidence.TABLE], tables[Claim.TABLE]
    confirmations = tables[Confirmation.TABLE]
    archived = sa.select(evidence.c.archive_record_id).distinct()
    held: set[str | None] = set(connection.scalars(archived))
    gone = sorted({stone.record_id for stone in archive.tombstones()} & held)
    places: set[Place] = set()
    records: set[str] = set()
    cited = [
        row["evidence_id"]
        for row in lookup(connection, evidence, evidence.c.archive_record_id, gone)
    ]
    for group in batched(cited, _LOOKUP_BATCH):
        stated = sa.select(claims.c.record_id).where(claims.c.evidence_id.in_(group))
        records.update(connection.scalars(stated.distinct()))
        named = sa.select(claims.c.kn_id, claims.c.field_id).distinct()
        repeated = confirmations.join(claims, claims.c.claim_key == confirmations.c.claim_key)
        for query in (
            named.where(claims.c.evidence_id.in_(group)),
            named.select_from(repeated).where(confirmations.c.evidence_id.in_(group)),
        ):
            places.update((row.kn_id, row.field_id) for row in connection.execute(query))
    related = _related(connection, tables, places)
    renew(connection, tables, state, Withdrawn(archive), cited)
    deleted: dict[str, set[str]] = defaultdict(set)
    tags = tag_table()
    for group in batched(cited, _LOOKUP_BATCH):
        for row in (Confirmation, Claim, Evidence):
            table = tables[row.TABLE]
            ended = table.delete().where(table.c.evidence_id.in_(group))
            deleted[row.TABLE].update(connection.scalars(ended.returning(table.c[row.KEY])))
        # A tag of a claim follows with the facts. No claim tells about a tag that an import wrote.
        connection.execute(tags.delete().where(tags.c.evidence_id.in_(group)))
    forget_evidence(connection, deleted)
    return places | related, records


def _related(
    connection: Connection, tables: Mapping[str, sa.Table], places: set[Place]
) -> set[Place]:
    """The facts that lose the claim before one of theirs, also those of another object."""
    if not places:
        return set()
    objects, fields = zip(*places, strict=True)
    found = related_claims(connection, tables, set(objects), set(fields))
    return {(claim.kn_id, claim.field_id) for claim in found}


def project(connection: Connection, archive: Archive) -> set[str]:
    """Restore the status and place of withdrawn claims. Return the keys that were not there."""
    changed: set[str] = set()
    for group in batched(receipts(archive), _LOOKUP_BATCH):
        changed |= _restore(connection, group)
    return changed


def _restore(
    connection: Connection, restored: Sequence[tuple[ClaimWithdrawal, datetime]]
) -> set[str]:
    if not restored:
        return set()
    tables = evidence_tables()
    status, places = tables[ClaimEvidenceStatus.TABLE], tables[WithdrawnClaim.TABLE]
    statement = insert(status).values([item.status(at).row() for item, at in restored])
    query = statement.on_conflict_do_update(
        index_elements=[status.c.claim_key],
        set_={name: statement.excluded[name] for name in ClaimEvidenceStatus.MUTABLE},
        where=status.c.status != TOMBSTONED,
    ).returning(status.c.claim_key)
    changed = set(connection.scalars(query))
    kept = insert(places).values([item.place(at).row() for item, at in restored])
    connection.execute(kept.on_conflict_do_nothing(index_elements=[places.c.claim_key]))
    return changed
