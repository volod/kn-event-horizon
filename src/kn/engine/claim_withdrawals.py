"""Keep the identity and the place of withdrawn claims, and delete their content from the database.

A receipt is written before the archive withdraws a capture. The tombstone of the capture activates
it, at once and in every rebuild. A rebuild cannot replay the capture, so the live database loses the
same rows at the withdrawal: every reader then sees the same, without a rule of its own. Only the sweep
deletes, as an administrator. A load leaves out what cites a withdrawn capture before it writes.
"""

from collections.abc import Iterator, Mapping, Sequence
from datetime import datetime
from itertools import batched

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.archive.catalog import is_withdrawn
from kn.engine.withdrawal_receipts import EMPTIED, ClaimWithdrawal, persist, receipts, receipts_lock
from kn.evidence.availability import TOMBSTONED, ClaimEvidenceStatus
from kn.evidence.model import Claim, Confirmation, Evidence
from kn.evidence.read import lookup, related_claims
from kn.evidence.records import Record, json_object
from kn.evidence.store import evidence_tables
from kn.evidence.withdrawn import WithdrawnClaim

_LOOKUP_BATCH = 500
NO_CONDITIONS = json_object({})
# The KN ID and field of a fact.
type Place = tuple[str, str]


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


def leave_out(
    archive: Archive, connection: Connection, rows: Sequence[Record]
) -> tuple[Record, ...]:
    """Record new claims that cite an already withdrawn capture, and return the rows to write.

    A newer version empties a value that arrives late, and its own page can be gone by then. Its claim
    keeps a receipt and a place, as if the capture had been withdrawn after it.
    """
    left = _citing_withdrawn(archive, rows)
    if not left:
        return tuple(rows)
    kept = [
        ClaimWithdrawal.of(row, left[row.key])
        for row in rows
        if isinstance(row, Claim) and row.key in left
    ]
    with receipts_lock(archive.root):
        for receipt in kept:
            persist(archive.root, receipt)
    stones = {stone.record_id: stone.withdrawn_at for stone in archive.tombstones()}
    _restore(connection, [(item, stones[item.archive_record_id]) for item in kept])
    return tuple(row for row in rows if row.key not in left)


def _citing_withdrawn(archive: Archive, rows: Sequence[Record]) -> dict[str, str]:
    """The withdrawn capture of each claim and confirmation that cites one, by row key."""
    cited = {
        row.key: row.evidence.archive_record_id
        for row in rows
        if isinstance(row, Claim | Confirmation) and row.evidence.archive_record_id is not None
    }
    gone = {key for key in set(cited.values()) if is_withdrawn(archive.root, key, None)}
    return {row: capture for row, capture in cited.items() if capture in gone}


def withdraw(connection: Connection, archive: Archive) -> tuple[int, set[Place]]:
    """Bring the database to the state of the archive. Return the new withdrawals and their facts.

    The evidence tells what is left to do, so an interrupted sweep is completed, and a second one
    changes nothing.
    """
    changed = project(connection, archive)
    return len(changed), _delete_content(connection, archive)


def _delete_content(connection: Connection, archive: Archive) -> set[Place]:
    """Delete what cites a withdrawn capture. Return the KN IDs and fields of its claims."""
    tables = evidence_tables()
    evidence, claims = tables[Evidence.TABLE], tables[Claim.TABLE]
    confirmations = tables[Confirmation.TABLE]
    archived = sa.select(evidence.c.archive_record_id).distinct()
    held: set[str | None] = set(connection.scalars(archived))
    gone = sorted({stone.record_id for stone in archive.tombstones()} & held)
    places: set[Place] = set()
    cited = [
        row["evidence_id"]
        for row in lookup(connection, evidence, evidence.c.archive_record_id, gone)
    ]
    for group in batched(cited, _LOOKUP_BATCH):
        named = sa.select(claims.c.kn_id, claims.c.field_id).distinct()
        repeated = confirmations.join(claims, claims.c.claim_key == confirmations.c.claim_key)
        for query in (
            named.where(claims.c.evidence_id.in_(group)),
            named.select_from(repeated).where(confirmations.c.evidence_id.in_(group)),
        ):
            places.update((row.kn_id, row.field_id) for row in connection.execute(query))
    related = _related(connection, tables, places)
    for group in batched(cited, _LOOKUP_BATCH):
        for table in (confirmations, claims, evidence):
            connection.execute(table.delete().where(table.c.evidence_id.in_(group)))
    return places | related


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
