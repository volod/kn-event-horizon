"""Write a projected ledger in the caller's transaction. A repeat stores nothing new."""

import logging
from collections.abc import Mapping, Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection

from kn.contracts.diagnostics import ContractError
from kn.interchange.ledger.contract import ledger_tables
from kn.interchange.ledger.errors import LedgerError

logger = logging.getLogger(__name__)

_ORDER = (
    "bindings",
    "field_owners",
    "field_sync",
    "plans",
    "plan_operations",
    "approvals",
    "conflicts",
    "receipts",
)


def apply(
    connection: Connection,
    rows: Mapping[str, Sequence[Mapping[str, object]]],
    tables: Mapping[str, sa.Table] | None = None,
) -> int:
    """Insert rows in one savepoint. Return how many were new.

    A key already stored with the same content is a no-op. Different content under that
    key fails the batch. The caller owns the transaction and the role.
    """
    if not connection.in_transaction():
        raise ValueError("ledger writes require a caller-owned transaction")
    chosen = tables or ledger_tables()
    added = 0
    with connection.begin_nested():
        for name in _ORDER:
            for row in rows[name]:
                added += _insert(connection, chosen[name], dict(row))
    logger.info(
        "replayed interchange ledger rows=%s new=%s",
        sum(len(rows[name]) for name in _ORDER),
        added,
    )
    return added


def _insert(connection: Connection, table: sa.Table, row: dict[str, object]) -> int:
    keys = list(table.primary_key.columns)
    inserted = connection.execute(
        insert(table).values(**row).on_conflict_do_nothing(index_elements=keys).returning(*keys)
    ).first()
    stored = (
        connection.execute(sa.select(table).where(*(key == row[key.name] for key in keys)))
        .mappings()
        .one()
    )
    if any(stored[name] != value for name, value in row.items()):
        raise LedgerError(
            (ContractError((table.name,), "idempotency", "keep the stored row for this key"),)
        )
    return int(inserted is not None)
