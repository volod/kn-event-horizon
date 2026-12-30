"""Durable entry point: journal the version and change set, then write claims in one transaction."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.evidence import store as evidence_store
from kn.evidence.availability import ClaimEvidenceStatus
from kn.evidence.model import Claim, Confirmation
from kn.evidence.read import stored_claim, stored_evidence
from kn.evidence.records import Record
from kn.identity import store
from kn.identity.journal import Journal, LockedJournal
from kn.identity.tracking.changes import Tracked, prepare
from kn.identity.tracking.claims import evidence_rows
from kn.identity.tracking.delivery import Delivery
from kn.identity.tracking.stored import Stored
from kn.instants import utc

type LeaveOut = Callable[[Connection, Sequence[Record]], Sequence[Record]]


@dataclass(frozen=True)
class Receipt:
    tracked: Tracked
    rows: tuple[Record, ...]
    # Evidence rows this call stored; a retried delivery stores none.
    written: int
    # Confirmations this call stored. A retried delivery states them again.
    confirmed: frozenset[str] = frozenset()


class SqlClaims:
    """Look up the claim identity even when replay omits its purged value."""

    def __init__(self, connection: Connection, tables: Mapping[str, sa.Table]) -> None:
        self.connection = connection
        self.tables = tables

    def stored_claims(
        self,
        record_id: str,
        field_id: str,
        version_id: str,
        change_set_id: str,
        item_key: str | None,
    ) -> Sequence[str]:
        table = self.tables[ClaimEvidenceStatus.TABLE]
        query = sa.select(table.c.claim_key).where(
            table.c.source_version_id == version_id,
            table.c.change_set_id == change_set_id,
            table.c.record_id == record_id,
            table.c.field_id == field_id,
            table.c.source_item_key == item_key,
        )
        return self.connection.scalars(query).all()

    def claim(self, claim_key: str) -> Claim | None:
        return stored_claim(self.connection, self.tables, claim_key)

    def observed(
        self, record_id: str, field_id: str, item_key: str | None, version_id: str, fetch_id: str
    ) -> Claim | Confirmation | None:
        """The confirmation of the fetch, or the claim that the fetch itself made."""
        status, rows = self.tables[ClaimEvidenceStatus.TABLE], self.tables[Confirmation.TABLE]
        slot = (
            status.c.record_id == record_id,
            status.c.field_id == field_id,
            status.c.source_item_key == item_key,
        )
        confirmed = (
            sa.select(rows)
            .join(status, status.c.claim_key == rows.c.claim_key)
            .where(rows.c.source_version_id == version_id, rows.c.fetch_id == fetch_id, *slot)
            .order_by(rows.c.recorded_at, rows.c.confirmation_id)
            .limit(1)
        )
        row = self.connection.execute(confirmed).mappings().first()
        if row is not None:
            evidence = stored_evidence(self.connection, self.tables, row["evidence_id"])
            return Confirmation(
                claim_key=row["claim_key"],
                source_version_id=version_id,
                evidence=evidence,
                observed_at=row["observed_at"],
                recorded_at=row["recorded_at"],
            )
        claims = self.tables[Claim.TABLE]
        made = (
            sa.select(claims.c.claim_key)
            .join(status, status.c.claim_key == claims.c.claim_key)
            .where(claims.c.source_version_id == version_id, claims.c.fetch_id == fetch_id, *slot)
            .order_by(claims.c.recorded_at, claims.c.claim_key)
            .limit(1)
        )
        key = self.connection.scalar(made)
        return None if key is None else self.claim(key)


def track(
    connection: Connection,
    journal: Journal,
    delivery: Delivery,
    *,
    actor: str,
    clock: Callable[[], datetime],
    tables: Mapping[str, sa.Table] | None = None,
    leave_out: LeaveOut | None = None,
) -> Receipt:
    """Track one mapped record delivery in a caller-owned READ COMMITTED transaction.

    The record or its parent must already be linked. Claims are validated before the journal
    append, so a refused delivery leaves no history. A rolled-back transaction can leave the
    journaled version pending; the same delivery retried completes its claims.

    `leave_out` records the rows whose page was withdrawn, and returns those to write. The receipt
    names all of them, because the claims before them end.
    """
    recorded_at = utc(clock())
    if recorded_at < delivery.fetched_at:
        raise ValueError("claims cannot be recorded before their fetch")
    tables = tables or evidence_store.evidence_tables()
    claims = SqlClaims(connection, tables)

    def write(locked: LockedJournal) -> tuple[Tracked, tuple[Record, ...]]:
        stored = Stored(delivery.record.record_id, claims)
        tracked, events = prepare(locked, delivery, actor=actor, restatable=stored.restatable)
        rows = evidence_rows(tracked, delivery, claims, recorded_at)
        locked.append_batch(events)
        return tracked, rows

    tracked, rows = store.apply(connection, journal, write)
    kept = rows if leave_out is None else leave_out(connection, rows)
    confirmed = _new_confirmations(connection, tables[Confirmation.TABLE], kept)
    written = evidence_store.record(connection, kept, tables)
    return Receipt(tracked, rows, written, confirmed)


def _new_confirmations(
    connection: Connection, table: sa.Table, rows: Sequence[Record]
) -> frozenset[str]:
    keys = {row.key for row in rows if isinstance(row, Confirmation)}
    if not keys:
        return frozenset()
    query = sa.select(table.c.confirmation_id).where(table.c.confirmation_id.in_(sorted(keys)))
    return frozenset(keys - set(connection.scalars(query)))
