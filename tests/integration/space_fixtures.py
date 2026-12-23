"""Representative canonical space rows for the combined model checkpoint."""

from typing import Any

from sqlalchemy.engine import Connection

from kn.db.platform import role_name
from kn.db.statements import ResetRole, SetRole
from kn.domains.space.fixtures import one_of_each
from kn.domains.space.store import write


def seed_space_fixture(connection: Connection) -> int:
    """Write one row of every canonical space table as the space loader."""
    rows = one_of_each()
    connection.execute(SetRole(role_name("space", "loader")))
    try:
        added = write(connection, rows)
        assert write(connection, rows) == 0
    finally:
        connection.execute(ResetRole())
    return added


def expected_space_rows() -> dict[str, list[dict[str, Any]]]:
    expected: dict[str, list[dict[str, Any]]] = {}
    for name, row in one_of_each():
        expected.setdefault(f"space.{name}", []).append(dict(row))
    return expected


def assert_space_snapshot(snapshot: dict[str, list[dict[str, Any]]]) -> None:
    for table, rows in expected_space_rows().items():
        stored = snapshot[table]
        assert len(stored) == len(rows), table
        for row in rows:
            assert row in stored, table
