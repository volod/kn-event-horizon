"""Supply writes in one caller-owned transaction.

Claim-backed rows are idempotent: a repeated key is a no-op and changed content under a stored key
fails the batch, as for evidence rows. Object rows are projections: a row for the same key
replaces the previous selection of facts, because a newer selection supersedes it, and a rerun
with the same selected facts changes nothing.
"""

from collections.abc import Iterable, Mapping

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection

from kn.evidence.store import write_row
from kn.supply.contract import supply_tables
from kn.supply.objects import Projected
from kn.supply.rows import Observed

type SupplyRow = Observed | Projected


def write(
    connection: Connection,
    rows: Iterable[SupplyRow],
    tables: Mapping[str, sa.Table] | None = None,
) -> int:
    """Write rows in one savepoint; return how many claim-backed rows or projections changed."""
    if not connection.in_transaction():
        raise ValueError("supply writes require a caller-owned transaction")
    tables = tables or supply_tables()
    changed = 0
    with connection.begin_nested():
        for item in rows:
            table = tables[item.TABLE]
            if isinstance(item, Projected):
                changed += _project(connection, table, item)
            else:
                changed += write_row(connection, table, item)
    return changed


def _project(connection: Connection, table: sa.Table, item: Projected) -> int:
    row = item.row()
    keys = [table.c[name] for name in item.KEYS]
    if [column.name for column in table.primary_key.columns] != list(item.KEYS):
        raise ValueError(f"{item.TABLE} keys differ from the contract's primary key")
    updates = {name: value for name, value in row.items() if name not in item.KEYS}
    statement = insert(table).values(**row)
    result = connection.execute(
        statement.on_conflict_do_update(
            index_elements=keys,
            set_=updates,
            # The same selected facts keep their row and its first projection time.
            where=sa.or_(
                *(
                    table.c[name].is_distinct_from(value)
                    for name, value in updates.items()
                    if name != "projected_at"
                )
            ),
        ).returning(*keys)
        if updates
        else statement.on_conflict_do_nothing(index_elements=keys).returning(*keys)
    ).first()
    return int(result is not None)
