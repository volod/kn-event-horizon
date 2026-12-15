"""Representative exchange-ledger rows for the combined model checkpoint."""

from pathlib import Path
from typing import Any

from sqlalchemy.engine import Connection

from kn.db.platform import role_name
from kn.db.statements import ResetRole, SetRole
from kn.interchange.ledger import apply, project
from kn.interchange.load import load
from tests.interchange.ledger_fixture import representative

ROOT = Path(__file__).resolve().parents[2]


def seed_ledger_fixture(connection: Connection) -> int:
    """Write the fixture as the interchange loader. A second write stores nothing."""
    catalog = load(ROOT)
    rows = project(representative(catalog), catalog)
    connection.execute(SetRole(role_name("interchange", "loader")))
    try:
        added = apply(connection, rows)
        assert apply(connection, rows) == 0
    finally:
        connection.execute(ResetRole())
    return added


def assert_ledger_snapshot(snapshot: dict[str, list[dict[str, Any]]]) -> None:
    catalog = load(ROOT)
    expected = project(representative(catalog), catalog)
    for name, rows in expected.items():
        assert snapshot[f"interchange.{name}"] == [dict(row) for row in rows], name
