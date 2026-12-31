"""The integration database runs the pinned server and refuses a login without a password."""

from pathlib import Path

import psycopg
import pytest
import yaml

from tests.integration.harness import (
    Connection,
    IntegrationDatabase,
)

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = yaml.safe_load((ROOT / "deploy" / "versions.yaml").read_text(encoding="utf-8"))
COMPONENTS = MANIFEST["images"]["postgres"]["components"]
# The bootstrap installs PostGIS only. The image's own init script would add more.
BOOTSTRAP_EXTENSIONS = ["plpgsql", "postgis"]


def test_the_database_runs_the_pinned_server_with_the_bootstrap_extensions(
    db_connection: Connection,
) -> None:
    row = db_connection.execute(
        "SELECT current_setting('server_version'), public.postgis_lib_version(), "
        "(SELECT extversion FROM pg_catalog.pg_extension WHERE extname = 'postgis'), "
        "(SELECT array_agg(extname::text ORDER BY extname) FROM pg_catalog.pg_extension)"
    ).fetchone()

    assert row is not None
    version, library, installed, extensions = row
    assert version.split()[0] == COMPONENTS["postgresql"]
    # The library comes with the image; the installed version stays until the bootstrap updates it.
    assert (library, installed) == (COMPONENTS["postgis"], COMPONENTS["postgis"])
    assert extensions == BOOTSTRAP_EXTENSIONS


def test_a_tcp_login_without_a_password_is_refused(
    integration_database: IntegrationDatabase, tmp_path: Path
) -> None:
    with pytest.raises(psycopg.OperationalError, match="password"):
        integration_database.connect(password="", passfile=str(tmp_path / "no-passfile")).close()
