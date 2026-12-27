"""The fast rebuild of the tests gives what the full one gives, and never hides a damaged schema."""

from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.db import rebuild as module
from kn.db.platform import SCHEMAS
from kn.db.rebuild import rebuild
from tests.contracts.test_registry import fixture_contracts
from tests.integration.fast_rebuild import REBUILD, FastRebuild, fingerprint, install

FOREIGN_KEY = sa.text(
    "SELECT quote_ident(conname) FROM pg_constraint "
    "WHERE conrelid = 'identity.attributes'::regclass AND contype = 'f' ORDER BY 1 LIMIT 1"
)
TABLES = sa.text(
    "SELECT format('%I.%I', n.nspname, c.relname) FROM pg_class c "
    "JOIN pg_namespace n ON n.oid = c.relnamespace "
    "WHERE c.relkind IN ('r', 'p') AND n.nspname = ANY(:schemas) ORDER BY 1"
)
DAMAGES = (
    "ALTER TABLE identity.objects ADD COLUMN probe int",
    "CREATE INDEX probe ON identity.objects (entity_class)",
    "ALTER TABLE identity.objects DISABLE TRIGGER ALL",
    "CREATE TABLE identity.probe (id int)",
    "DROP TABLE identity.objects CASCADE",
    "ALTER TABLE identity.attributes DROP CONSTRAINT {foreign_key}",
    "GRANT SELECT ON identity.objects TO PUBLIC",
    "COMMENT ON COLUMN identity.objects.entity_class IS 'probe'",
    "ALTER TABLE identity.objects ALTER COLUMN entity_class SET DEFAULT 'probe'",
    "ALTER TABLE identity.objects ALTER COLUMN entity_class DROP NOT NULL",
    "ALTER TABLE identity.objects OWNER TO CURRENT_USER",
    "CREATE FUNCTION identity.probe() RETURNS int LANGUAGE sql AS 'SELECT 1'",
    "UPDATE system.installed_contracts SET digest = reverse(digest)",
)


def _content(connection: Connection) -> dict[str, tuple[object, ...]]:
    """The row count and a digest of the rows of every KN table."""
    return {
        table: tuple(
            connection.exec_driver_sql(
                "SELECT count(*), md5(string_agg(x::text, ',' ORDER BY x::text COLLATE \"C\")) "
                f"FROM {table} x"
            ).one()
        )
        for table in connection.scalars(TABLES, {"schemas": list(SCHEMAS)})
    }


def test_a_fast_rebuild_equals_a_full_one_and_needs_intact_schemas(
    rebuild_connection: Connection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    connection, fast = rebuild_connection, FastRebuild()
    install(monkeypatch, fast)
    rebuild(connection, data_dir=tmp_path)
    rows, schemas = _content(connection), fingerprint(connection)
    # Rows that every rebuild restores, and a row that none does.
    connection.exec_driver_sql(
        "INSERT INTO system.source_catalogue SELECT (jsonb_populate_record(c, "
        """'{"source_id": "probe", "original_id": "probe"}')).* """
        "FROM system.source_catalogue c LIMIT 1"
    )
    connection.exec_driver_sql("DELETE FROM system.source_catalogue WHERE source_id <> 'probe'")
    rebuild(connection, data_dir=tmp_path)
    assert fast.counts == {"fast": 1, "full": 1}
    assert _content(connection) == rows
    assert fingerprint(connection) == schemas
    # The proof of the session template, which the other tests use, is that of a full rebuild.
    assert REBUILD.verified in (None, schemas)

    deployed = module.deployment()
    assert fast.intact(connection, deployed)
    assert not fast.intact(connection, fixture_contracts())
    foreign_key = connection.scalar(FOREIGN_KEY)
    for damage in DAMAGES:
        savepoint = connection.begin_nested()
        connection.exec_driver_sql(damage.format(foreign_key=foreign_key))
        assert not fast.intact(connection, deployed), damage
        savepoint.rollback()
    with monkeypatch.context() as patched:
        real = module.verify
        patched.setattr(module, "verify", lambda *args: real(*args))
        assert not fast.intact(connection, deployed)
    assert fast.intact(connection, deployed)


def test_worker_seed_matches_clean_rebuild_and_rolls_back(
    seeded_connection: Connection, tmp_path: Path
) -> None:
    connection = seeded_connection
    initial = _content(connection)
    with connection.begin_nested() as probe:
        connection.exec_driver_sql("DELETE FROM system.source_catalogue")
        assert _content(connection) != initial
        probe.rollback()
    assert _content(connection) == initial
    rebuild(connection, data_dir=tmp_path)
    assert _content(connection) == initial
