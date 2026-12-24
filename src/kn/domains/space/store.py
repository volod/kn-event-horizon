"""Canonical space fixture writes in one caller-owned transaction."""

from collections.abc import Iterable, Mapping
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection

from kn.domains.space.contract import space_tables

type SpaceRow = tuple[str, Mapping[str, Any]]


def write(
    connection: Connection,
    rows: Iterable[SpaceRow],
    tables: Mapping[str, sa.Table] | None = None,
) -> int:
    """Insert rows; a repeat is a no-op and changed content under a stored key is refused.

    An observation is never overwritten, and a different reading under its key fails the whole
    batch instead of vanishing. PostgreSQL compares the values, so geometry compares as geometry.
    """
    if not connection.in_transaction():
        raise ValueError("space writes require a caller-owned transaction")
    tables = tables or space_tables()
    changed = 0
    with connection.begin_nested():
        for name, row in rows:
            table = tables[name]
            values = dict(row)
            keys = list(table.primary_key.columns)
            inserted = connection.execute(
                insert(table)
                .values(**values)
                .on_conflict_do_nothing(index_elements=keys)
                .returning(*keys)
            ).first()
            if inserted is None and not _stored_equal(connection, table, values):
                raise ValueError(f"space.{name} already stores different content under this key")
            changed += int(inserted is not None)
    return changed


def _stored_equal(connection: Connection, table: sa.Table, values: Mapping[str, Any]) -> bool:
    same = [
        table.c[name].is_not_distinct_from(sa.bindparam(None, value, type_=table.c[name].type))
        for name, value in values.items()
    ]
    keys = [column == values[column.name] for column in table.primary_key.columns]
    return bool(connection.scalar(sa.select(sa.and_(*same)).select_from(table).where(*keys)))
