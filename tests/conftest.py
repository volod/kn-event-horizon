"""Shared pytest configuration: the local-only markers and the database fixtures.

Three tiers: GitHub Actions runs only the lightweight unit tests, UNIT_SELECTION, through make
ci-github. Tests that need a service endpoint carry the integration marker; make ci-dev adds those
that are not heavy, DEV_SELECTION, for regular development. Tests that need large memory or a long
run time carry the heavy marker and run only at group audits and releases, make ci-release, HEAVY_SELECTION, after the others.

Tests under tests/integration/, and tests that use the integration_database fixture directly or
through another fixture, are marked integration. They skip with a reason when no database is
configured. Tests with the inventree marker need the seeded InvenTree test stack; they are also
integration and heavy, run through make test-inventree, and skip elsewhere.
"""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
import sqlalchemy as sa

from tests.integration.harness import (
    NOT_CONFIGURED,
    Connection,
    HarnessError,
    IntegrationDatabase,
    ScratchSchemas,
)
from tests.integration.worker_databases import WorkerDatabase, scratch_database

# The shared book-rights fixture, `book_rights_cases`, for every export suite, the guard that keeps
# temporary files of a test session off the system (tests/garbage_guard.py), the report of slow
# tests without the heavy marker (tests/tier_report.py), and the parallel runs.
# Parallel runs with a database per process (tests/parallel_runs.py).
pytest_plugins = (
    "tests.gate_evidence",
    "tests.books.export_rights",
    "tests.garbage_guard",
    "tests.parallel_runs",
    # After the parallel runs, whose database decides the memory budget of a worker.
    "tests.memory_pause",
    "tests.tier_report",
)

INTEGRATION_MARKER = "integration"
HEAVY_MARKER = "heavy"
INVENTREE_MARKER = "inventree"
# The -m expressions of the Makefile; tests/deploy/test_ci_workflow.py checks that they agree.
UNIT_SELECTION = f"not {INTEGRATION_MARKER} and not {HEAVY_MARKER}"
DEV_SELECTION = f"{INTEGRATION_MARKER} and not {HEAVY_MARKER}"
HEAVY_SELECTION = HEAVY_MARKER
COVERAGE_SELECTION = f"not {HEAVY_MARKER}"
INTEGRATION_FIXTURE = "integration_database"
INTEGRATION_DIRECTORY = Path(__file__).resolve().parent / "integration"


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        f"{INTEGRATION_MARKER}: needs the integration database; runs only locally "
        "(make test-integration, make ci-dev, make ci-local)",
    )
    config.addinivalue_line(
        "markers",
        f"{HEAVY_MARKER}: needs large memory or a long run time (about 10 seconds or more); runs "
        "only at group audits and releases (make test-heavy, make ci-release)",
    )
    config.addinivalue_line(
        "markers",
        "full_rebuild: tests the rebuild itself, so it always recreates and verifies the schemas",
    )
    config.addinivalue_line(
        "markers",
        f"{INVENTREE_MARKER}: needs the seeded InvenTree test stack; runs through make "
        "test-inventree, which starts and stops it",
    )


# Runs before the mark plugin deselects by -m, so that -m sees the added markers.
@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        in_directory = item.path.is_relative_to(INTEGRATION_DIRECTORY)
        if in_directory or INTEGRATION_FIXTURE in getattr(item, "fixturenames", ()):
            item.add_marker(INTEGRATION_MARKER)
        if item.get_closest_marker(INVENTREE_MARKER) is not None:
            item.add_marker(INTEGRATION_MARKER)
            item.add_marker(HEAVY_MARKER)


@pytest.fixture(autouse=True)
def isolate_integration_archive(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Rebuild only fixture archives explicitly configured by a test."""
    if request.node.get_closest_marker(INTEGRATION_MARKER) is not None:
        monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", "")
        monkeypatch.setenv("KN_RAW_INDEX_DIR", "")


@pytest.fixture(autouse=True)
def fast_rebuild(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Rebuild intact KN schemas by emptying them (tests/integration/fast_rebuild.py)."""
    if request.node.get_closest_marker(INTEGRATION_MARKER) is not None:
        # Imported here: the unit tests need none of it.
        from tests.integration.fast_rebuild import install_for

        install_for(monkeypatch, request.node)


@pytest.fixture(autouse=True)
def default_diagnostic_level(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run `kn` at its default diagnostic level; a local .env may set LOG_LEVEL."""
    monkeypatch.delenv("LOG_LEVEL", raising=False)


@pytest.fixture(scope="session")
def integration_database() -> Iterator[IntegrationDatabase]:
    """This process's database, checked once per session. Skips when none is configured.

    In a test session (tests/parallel_runs.py) it is a clone of the governed template, private to
    this process and dropped at its end; otherwise it is the configured database itself. A
    configured database that cannot be used stops the whole run with one message: every later
    integration test would fail at setup with the same error.
    """
    worker = None
    try:
        database = IntegrationDatabase.from_environment(os.environ)
        if database is not None:
            database.check()
            worker = WorkerDatabase.open(database, os.environ)
    except HarnessError as error:
        problem = str(error)
    else:
        if database is None:
            pytest.skip(NOT_CONFIGURED)
        if worker is None:
            yield database
            return
        with worker as clone:
            yield clone
        return
    # Outside the handler, so pytest prints no chained exception.
    pytest.exit(f"ERROR: {problem}", returncode=pytest.ExitCode.TESTS_FAILED)


@pytest.fixture
def command_database(integration_database, monkeypatch):
    """Point unmocked commands at this worker's database using the actual application files."""
    from psycopg.conninfo import conninfo_to_dict

    params = conninfo_to_dict(integration_database.conninfo)
    url = sa.URL.create(
        "postgresql", host=params["host"], port=int(params["port"]), database=params["dbname"]
    )
    monkeypatch.setenv("KN_DATABASE_URL", str(url))
    return url


@pytest.fixture(scope="session")
def committed_database(integration_database: IntegrationDatabase) -> Iterator[str]:
    """The one database of this process for tests that commit, created on first use."""
    with scratch_database(integration_database, "committed", governed=True) as name:
        yield name


@pytest.fixture
def committed_engine(
    integration_database: IntegrationDatabase, committed_database: str
) -> Iterator[sa.Engine]:
    """An engine for a test that commits. The test starts with `rebuild`, which empties the tables
    that an earlier test filled, so no test needs a database of its own."""
    engine = sa.create_engine(
        "postgresql+psycopg://",
        creator=lambda: integration_database.connect(dbname=committed_database),
    )
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture(scope="session")
def scratch_schemas(integration_database: IntegrationDatabase) -> Iterator[ScratchSchemas]:
    """Scratch schemas private to this session. They are dropped when the session ends."""
    scratch = ScratchSchemas.create(integration_database)
    try:
        yield scratch
    finally:
        scratch.close()


@pytest.fixture
def db_connection(integration_database: IntegrationDatabase) -> Iterator[Connection]:
    """A new connection per test. Work that the test does not commit is rolled back."""
    connection = integration_database.connect()
    try:
        yield connection
    finally:
        connection.close()


from tests.domains.space.satcom.fixtures import source_package  # noqa: E402, F401
