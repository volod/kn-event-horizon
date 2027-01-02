"""Writes of the canonical space tables in one caller-owned transaction.

`replace_rows` keeps a projection equal to its claims and facts. `write` adds given rows, such as the
representative ones, and refuses a change.
"""

from collections.abc import Iterable, Mapping
from itertools import batched
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection, RowMapping

from kn.contracts.sqlalchemy import Geometry
from kn.domains.space.contract import space_tables
from kn.evidence.read import LOOKUP_BATCH

type Row = dict[str, Any]
type SpaceRow = tuple[str, Mapping[str, Any]]


def replace_rows(
    connection: Connection,
    table: sa.Table,
    stored: Iterable[RowMapping],
    expected: Iterable[Row],
) -> None:
    """Delete the stored rows that no longer hold and insert the new ones. Equal rows stay as they are.

    A shape is not compared. Another shape comes from another claim, which changes the key of an
    observation and the fact digest of an object.
    """
    keys = [column.name for column in table.primary_key.columns]
    compared = [column.name for column in table.columns if not isinstance(column.type, Geometry)]

    def key(row: Mapping[str, Any] | RowMapping) -> tuple[Any, ...]:
        return tuple(row[name] for name in keys)

    left = {key(row): row for row in expected}
    ended = []
    for row in stored:
        wanted = left.get(key(row))
        if wanted is not None and all(row[name] == wanted[name] for name in compared):
            del left[key(row)]
        else:
            ended.append(key(row))
    for group in batched(sorted(ended), LOOKUP_BATCH):
        connection.execute(table.delete().where(sa.tuple_(*table.primary_key.columns).in_(group)))
    if left:
        connection.execute(table.insert(), [left[item] for item in sorted(left)])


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
