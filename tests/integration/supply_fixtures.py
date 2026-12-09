"""Representative supply rows for the combined model checkpoint."""

from typing import Any

from sqlalchemy.engine import Connection

from kn.db.platform import role_name
from kn.db.statements import ResetRole, SetRole
from kn.supply.store import write
from tests.supply.fixtures import one_of_each


def seed_supply_fixture(connection: Connection) -> int:
    """Write one row of every supply table as the supply loader; rerunning changes nothing."""
    rows = one_of_each()
    connection.execute(SetRole(role_name("supply", "loader")))
    try:
        added = write(connection, rows)
        assert write(connection, rows) == 0
    finally:
        connection.execute(ResetRole())
    return added


def expected_supply_rows() -> dict[str, list[dict[str, Any]]]:
    """The fixture rows by qualified table name, as an independent expectation."""
    expected: dict[str, list[dict[str, Any]]] = {}
    for row in one_of_each():
        expected.setdefault(f"supply.{row.TABLE}", []).append(row.row())
    return expected


def assert_supply_snapshot(snapshot: dict[str, list[dict[str, Any]]]) -> None:
    for table, rows in expected_supply_rows().items():
        stored = snapshot[table]
        assert len(stored) == len(rows), table
        for row in rows:
            assert row in stored, table
