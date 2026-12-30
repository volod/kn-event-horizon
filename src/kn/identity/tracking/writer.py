"""Durable entry point: journal the version and change set, then write claims in one transaction."""

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.evidence import store as evidence_store
from kn.evidence.availability import ClaimEvidenceStatus
from kn.evidence.model import Claim, Confirmation
from kn.evidence.read import stored_claim, stored_evidence
from kn.evidence.records import Record
from kn.evidence.withdrawn import WithdrawnClaim
from kn.identity import store
from kn.identity.journal import Journal, LockedJournal
from kn.identity.tracking.changes import Tracked, prepare
from kn.identity.tracking.claims import Rows, evidence_rows
from kn.identity.tracking.delivery import Delivery
from kn.identity.tracking.stored import Holder, Slot, Stored
from kn.instants import utc


class Withdrawals(Protocol):
    """What the archive says about withdrawn captures."""

    def is_withdrawn(self, archive_record_id: str) -> bool: ...

    def bars(self, purged_record_id: str, archive_record_id: str, slot: Slot) -> bool: ...

    def leave_out(
        self, connection: Connection, rows: Sequence[Record], withheld: Collection[str]
    ) -> Sequence[Record]:
        """Record the withheld rows and those whose capture is gone, and return those to write."""
        ...


class NoWithdrawals:
    """An archive that keeps every capture."""

    def is_withdrawn(self, archive_record_id: str) -> bool:
        return False

    def bars(self, purged_record_id: str, archive_record_id: str, slot: Slot) -> bool:
        return False

    def leave_out(
        self, connection: Connection, rows: Sequence[Record], withheld: Collection[str]
    ) -> Sequence[Record]:
        return rows


@dataclass(frozen=True)
class Receipt:
    tracked: Tracked
    rows: tuple[Record, ...]
    # Evidence rows this call stored; a retried delivery stores none.
    written: int
    # Confirmations this call stored. A retried delivery states them again.
    confirmed: frozenset[str] = frozenset()
    # The claims among the rows whose purged content stays out.
    withheld: frozenset[str] = frozenset()


class SqlClaims:
    """Look up the claim identity even when replay omits its purged value."""

    def __init__(
        self,
        connection: Connection,
        tables: Mapping[str, sa.Table],
        withdrawals: Withdrawals | None = None,
    ) -> None:
        self.connection = connection
        self.tables = tables
        self.withdrawals = withdrawals or NoWithdrawals()

    def is_withdrawn(self, archive_record_id: str) -> bool:
        return self.withdrawals.is_withdrawn(archive_record_id)

    def bars(self, purged_record_id: str, archive_record_id: str, slot: Slot) -> bool:
        return self.withdrawals.bars(purged_record_id, archive_record_id, slot)

    def withdrawn(self, claim_key: str) -> WithdrawnClaim | None:
        table = self.tables[WithdrawnClaim.TABLE]
        query = sa.select(table).where(table.c.claim_key == claim_key)
        row = self.connection.execute(query).mappings().one_or_none()
        return None if row is None else WithdrawnClaim.of(row)

    def holder(self, claim_key: str) -> Holder | None:
        table = self.tables[Claim.TABLE]
        query = sa.select(table.c.claim_key, table.c.source_version_id, table.c.fetch_id).where(
            sa.or_(table.c.claim_key == claim_key, table.c.renews == claim_key)
        )
        row = self.connection.execute(query).one_or_none()
        return None if row is None else Holder(row.claim_key, row.source_version_id, row.fetch_id)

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
        holder = self.holder(claim_key)
        return None if holder is None else stored_claim(self.connection, self.tables, holder.key)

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
        return None if key is None else stored_claim(self.connection, self.tables, key)


def track(
    connection: Connection,
    journal: Journal,
    delivery: Delivery,
    *,
    actor: str,
    clock: Callable[[], datetime],
    tables: Mapping[str, sa.Table] | None = None,
    withdrawals: Withdrawals | None = None,
) -> Receipt:
    """Track one mapped record delivery in a caller-owned READ COMMITTED transaction.

    The record or its parent must already be linked. Claims are validated before the journal
    append, so a refused delivery leaves no history. A rolled-back transaction can leave the
    journaled version pending; the same delivery retried completes its claims.

    `withdrawals` records the rows whose page is gone, and returns those to write. The receipt names all
    of them, because the claims before them end.
    """
    recorded_at = utc(clock())
    if recorded_at < delivery.fetched_at:
        raise ValueError("claims cannot be recorded before their fetch")
    tables = tables or evidence_store.evidence_tables()
    withdrawals = withdrawals or NoWithdrawals()
    claims = SqlClaims(connection, tables, withdrawals)

    def write(locked: LockedJournal) -> tuple[Tracked, Rows]:
        stored = Stored(delivery.record.record_id, claims)
        tracked, events = prepare(locked, delivery, actor=actor, restatable=stored.restatable)
        rows = evidence_rows(tracked, delivery, claims, recorded_at)
        locked.append_batch(events)
        return tracked, rows

    tracked, made = store.apply(connection, journal, write)
    rows, withheld = made.result, made.withheld
    kept = withdrawals.leave_out(connection, rows, withheld)
    confirmed = _new_confirmations(connection, tables[Confirmation.TABLE], kept)
    written = evidence_store.record(connection, kept, tables)
    return Receipt(tracked, rows, written, confirmed, withheld)


def _new_confirmations(
    connection: Connection, table: sa.Table, rows: Sequence[Record]
) -> frozenset[str]:
    keys = {row.key for row in rows if isinstance(row, Confirmation)}
    if not keys:
        return frozenset()
    query = sa.select(table.c.confirmation_id).where(table.c.confirmation_id.in_(sorted(keys)))
    return frozenset(keys - set(connection.scalars(query)))
