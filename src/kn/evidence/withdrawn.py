"""The places of withdrawn claims, and the one relation by which readers find what replaced a claim.

A withdrawal deletes the claims, confirmations and evidence of a capture, as a rebuild leaves them
out. The place of each claim stays: what it replaced and when. The claim that it replaced is still
replaced, so an earlier value does not return. When the source stated the same in another capture, a
claim that `renews` the withdrawn one stands in its place. The order is one of places. A reader that
asks what comes after a claim uses `withdrawals` or `places`, never the columns of the claims alone.
"""

from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping
from datetime import datetime
from typing import Any, ClassVar, Self

import sqlalchemy as sa
from sqlalchemy.engine import Connection, RowMapping

from kn.archive.model import RecordID
from kn.evidence.model import Claim
from kn.evidence.read import lookup
from kn.evidence.records import Record
from kn.evidence.vocabulary import AssertionType, EvidenceClass, RevisionKind
from kn.identity.model import KnId
from kn.keys.registry import Digest
from kn.keys.typed import ClaimKey, RecordKey
from kn.review.model import Instant, Text

type Tables = Mapping[str, sa.Table]
# What the order of claims is read from.
_PLACE = ("claim_key", "supersedes", "precedes", "revision_kind", "valid_from", "recorded_at")


class WithdrawnClaim(Record):
    TABLE: ClassVar[str] = "withdrawn_claims"
    KEY: ClassVar[str] = "claim_key"

    claim_key: ClaimKey
    kn_id: KnId
    field_id: Text
    record_id: RecordKey
    source_version_id: Digest
    supersedes: ClaimKey | None
    precedes: ClaimKey | None
    renews: ClaimKey | None
    revision_kind: RevisionKind | None
    valid_from: Instant | None
    # What a new claim in this place needs, because a later capture stated the same.
    assertion_type: AssertionType
    evidence_class: EvidenceClass
    # Whether a later empty statement that names no conditions can mean others than none: the claim
    # stated some, or it was such an empty statement itself.
    conditional: bool
    recorded_at: Instant
    archive_record_id: RecordID
    withdrawn_at: Instant

    @property
    def key(self) -> str:
        return self.claim_key

    @property
    def place(self) -> str:
        return self.renews or self.claim_key

    @property
    def starts_at(self) -> datetime | None:
        return self.valid_from

    def _key(self, columns: dict[str, Any]) -> str:
        return self.claim_key

    def columns(self) -> dict[str, Any]:
        return self.model_dump(exclude={self.KEY})

    @classmethod
    def of(cls, row: RowMapping) -> Self:
        return cls.model_validate({name: row[name] for name in cls.model_fields})


def withdrawals(
    connection: Connection, tables: Tables, claims: Iterable[Claim] | None = None
) -> tuple[WithdrawnClaim, ...]:
    """The withdrawn claims in the places of the given claims or right beside them, or all of them."""
    table = tables[WithdrawnClaim.TABLE]
    if claims is None:
        rows: Iterable[RowMapping] = connection.execute(sa.select(table)).mappings()
        return tuple(WithdrawnClaim.of(row) for row in rows)
    given = {claim.place: claim for claim in claims}
    named = {
        key
        for claim in given.values()
        for key in (claim.supersedes, claim.precedes, claim.renews)
        if key
    }
    found = {
        row["claim_key"]: WithdrawnClaim.of(row)
        for column, keys in (
            (table.c.supersedes, given.keys()),
            (table.c.precedes, given.keys()),
            (table.c.claim_key, named),
        )
        for row in lookup(connection, table, column, keys)
    }
    return tuple(found.values())


class Beside:
    """The withdrawn claims in the places of some claims or beside them, found without a search of all."""

    def __init__(self, withdrawn: Iterable[WithdrawnClaim]) -> None:
        self.by_key: dict[str, WithdrawnClaim] = {}
        self.by_neighbor: dict[str, list[WithdrawnClaim]] = defaultdict(list)
        for item in withdrawn:
            self.by_key[item.key] = item
            for key in {item.supersedes, item.precedes} - {None}:
                self.by_neighbor[str(key)].append(item)

    def of(self, claims: Iterable[Claim]) -> tuple[WithdrawnClaim, ...]:
        if not self.by_key:
            return ()
        found: dict[str, WithdrawnClaim] = {}
        for claim in claims:
            keys = (claim.supersedes, claim.precedes, claim.renews)
            named = (self.by_key.get(key or "") for key in keys)
            for item in (*self.by_neighbor.get(claim.place, ()), *named):
                if item is not None:
                    found[item.key] = item
        return tuple(found.values())


def shown_withdrawals(
    connection: Connection, tables: Tables, claim_keys: Collection[str]
) -> list[dict[str, Any]]:
    """The rows of those of the claims that were withdrawn, by claim key."""
    table = tables[WithdrawnClaim.TABLE]
    rows = [dict(row) for row in lookup(connection, table, table.c.claim_key, claim_keys)]
    return sorted(rows, key=lambda row: row["claim_key"])


def places(tables: Tables, name: str) -> sa.Subquery:
    """The place of every claim that was ever recorded, also of a withdrawn one.

    A claim that renews another one adds no place, because the withdrawn one keeps it.
    """
    held = (tables[Claim.TABLE], tables[WithdrawnClaim.TABLE])
    parts = [
        sa.select(*(table.c[column] for column in _PLACE)).where(table.c.renews.is_(None))
        for table in held
    ]
    return sa.union_all(*parts).subquery(name)


def place_of(claims: sa.FromClause) -> sa.ColumnElement[str]:
    """The key by which `places` names the place of a claim."""
    return sa.func.coalesce(claims.c.renews, claims.c.claim_key)
