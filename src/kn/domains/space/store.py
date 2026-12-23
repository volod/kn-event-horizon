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
    """Insert fixture rows; a repeated primary key is a no-op."""
    if not connection.in_transaction():
        raise ValueError("space writes require a caller-owned transaction")
    tables = tables or space_tables()
    changed = 0
    with connection.begin_nested():
        for name, row in rows:
            table = tables[name]
            keys = list(table.primary_key.columns)
            inserted = connection.execute(
                insert(table)
                .values(**dict(row))
                .on_conflict_do_nothing(index_elements=keys)
                .returning(*keys)
            ).first()
            changed += int(inserted is not None)
    return changed
