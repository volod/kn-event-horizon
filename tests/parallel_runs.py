"""Pytest plugin: parallel test runs sized to this computer, with a database per process.

- `-n auto` (pytest-xdist) asks `tests/worker_sizing.py` for the worker count; the run prints it
  and the resource that limited it when it starts. `-n 0` runs one process. A database or heavy
  run without memory for one worker stops before its first test.
- When an integration database is configured, the controller opens a `TestSession`: every test
  process then works on its own clone (tests/integration/worker_databases.py), and the session
  drops them at its end, or the next session does after a killed run.
- Tests marked `serial`, which measure time, run alone: they run after the other tests,
  and in parallel runs each test holds a shared advisory lock that a serial test takes exclusively.
- `--run-evidence DIR` writes `DIR/<run-id>/run.json`: worker count, host resources, duration,
  outcome counts, and peak memory.
"""

import os
import time
from collections.abc import Generator
from pathlib import Path
from typing import Any

import psycopg
import pytest

from tests.garbage_guard import is_worker
from tests.integration.harness import Connection, HarnessError, IntegrationDatabase
from tests.integration.worker_databases import TOKEN_VARIABLE, TestSession, coordination
from tests.run_evidence import RunFacts, peak_rss, write_evidence
from tests.worker_sizing import (
    HEAVY,
    INTEGRATION,
    UNIT,
    WHOLE,
    Load,
    Sizing,
    host_resources,
    override_from,
    selects_heavy,
    share_from,
    shared,
    shortage,
    size_workers,
)

SERIAL_MARKER = "serial"
# Advisory lock class "KNTX": orders serial tests against the others.
SERIAL_LOCK_CLASS = 0x4B4E5458
# The lock table holds max_locks_per_transaction entries per connection and prepared transaction.
SERVER_CAPACITY_QUERY = """
SELECT current_setting('max_connections')::int - (
    SELECT count(*) FROM pg_catalog.pg_stat_activity WHERE backend_type = 'client backend'
)::int,
current_setting('max_locks_per_transaction')::int * (
    current_setting('max_connections')::int + current_setting('max_prepared_transactions')::int
) - (SELECT count(*) FROM pg_catalog.pg_locks)::int
"""
_BASE = pytest.StashKey[IntegrationDatabase | None]()
_SESSION = pytest.StashKey[TestSession]()
_SIZING = pytest.StashKey[Sizing]()
_STARTED = pytest.StashKey[float]()
_WORKER_PEAKS = pytest.StashKey[list[int]]()
_WORKER_DESELECTED = pytest.StashKey[list[int]]()
_DESELECTED = pytest.StashKey[int]()
_LOCK = pytest.StashKey[Connection]()


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--run-evidence",
        type=Path,
        help="Write the worker count, resources, duration and peak memory below this directory",
    )


def _base_database() -> IntegrationDatabase | None:
    try:
        return IntegrationDatabase.from_environment(os.environ)
    except HarnessError:
        # The integration_database fixture reports the problem with its hint.
        return None


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        f"{SERIAL_MARKER}: measures time or scale, so it runs alone after the other tests",
    )
    config.stash[_STARTED] = time.monotonic()
    config.stash[_WORKER_PEAKS] = []
    config.stash[_WORKER_DESELECTED] = []
    config.stash[_DESELECTED] = 0
    # Read before a worker points KN_TEST_DATABASE_URL at its clone.
    base = config.stash[_BASE] = _base_database()
    if base is None or is_worker(config) or os.environ.get(TOKEN_VARIABLE):
        return
    try:
        session = TestSession.open(base)
    except psycopg.OperationalError:
        # A server that does not answer: the integration_database fixture reports it with a hint.
        return
    config.stash[_SESSION] = session
    os.environ[TOKEN_VARIABLE] = f"{session.token:x}"


def pytest_unconfigure(config: pytest.Config) -> None:
    lock = config.stash.get(_LOCK, None)
    if lock is not None:
        lock.close()
    session = config.stash.get(_SESSION, None)
    if session is not None:
        os.environ.pop(TOKEN_VARIABLE, None)
        session.close()
    directory = config.getoption("--run-evidence", None)
    if directory is not None and not is_worker(config):
        facts = RunFacts(
            time.monotonic() - config.stash[_STARTED],
            config.stash.get(_WORKER_PEAKS, []),
            config.stash.get(_SIZING, None),
            config.stash.get(_WORKER_DESELECTED, []),
        )
        write_evidence(config, Path(directory), facts)


def server_capacity(base: IntegrationDatabase | None) -> tuple[int | None, int | None]:
    """Free connections and free lock table entries of the database server, when it answers."""
    if base is None:
        return None, None
    try:
        with base.connect() as connection:
            row = connection.execute(SERVER_CAPACITY_QUERY).fetchone()
    except psycopg.Error:
        return None, None
    return (int(row[0]), int(row[1])) if row else (None, None)


def has_database(config: pytest.Config) -> bool:
    return config.stash.get(_BASE, None) is not None


def run_load(database: bool, markexpr: str) -> Load:
    """The kind of this run. Only the local targets configure a database."""
    if not database:
        return UNIT
    return HEAVY if selects_heavy(markexpr) else INTEGRATION


@pytest.hookimpl(optionalhook=True)
def pytest_xdist_auto_num_workers(config: pytest.Config) -> int:
    # pytest-xdist asks before pytest_configure runs.
    base = _base_database()
    resources = shared(host_resources(*server_capacity(base)), share_from(os.environ))
    load = run_load(base is not None, config.getoption("markexpr", "") or "")
    override = override_from(os.environ)
    problem = shortage(resources, load, override=override)
    if problem is not None:
        raise pytest.UsageError(problem)
    sizing = size_workers(resources, load, override=override)
    config.stash[_SIZING] = sizing
    return sizing.workers


def session_lines(config: pytest.Config) -> list[str]:
    """What the run chose: the worker count and its limit, and the session's databases."""
    lines = []
    sizing = config.stash.get(_SIZING, None)
    if sizing is not None:
        lines.append(f"test workers: {sizing.describe()}")
    session = config.stash.get(_SESSION, None)
    if session is not None:
        lines.append(f"test databases: session {session.token:08x}, one clone per process")
        if session.dropped:
            lines.append(f"dropped databases of finished sessions: {', '.join(session.dropped)}")
    return lines


def pytest_sessionstart(session: pytest.Session) -> None:
    # Written also under -q, which hides the report header.
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    if reporter is None or is_worker(session.config):
        return
    for line in session_lines(session.config):
        reporter.write_line(line)


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    serial = [item for item in items if item.get_closest_marker(SERIAL_MARKER) is not None]
    if serial and share_from(os.environ) < WHOLE:
        # The lock below orders the tests of one run only.
        raise pytest.UsageError("serial tests measure time; run them without PYTEST_SHARE")
    # Stable: serial tests keep their order, after every other test.
    items.sort(key=lambda item: item.get_closest_marker(SERIAL_MARKER) is not None)


def _lock_connection(config: pytest.Config) -> Connection | None:
    base = config.stash.get(_BASE, None)
    if base is None or not is_worker(config) or not os.environ.get(TOKEN_VARIABLE):
        return None
    connection = config.stash.get(_LOCK, None)
    if connection is None:
        connection = config.stash[_LOCK] = coordination(base).connect(autocommit=True)
    return connection


@pytest.hookimpl(wrapper=True)
def pytest_runtest_protocol(item: pytest.Item) -> Generator[None, object, object]:
    connection = _lock_connection(item.config)
    if connection is None:
        return (yield)
    token = int(os.environ[TOKEN_VARIABLE], 16)
    mode = "" if item.get_closest_marker(SERIAL_MARKER) is not None else "_shared"
    # PostgreSQL queues lock requests in order, so a waiting serial test is not starved.
    connection.execute(
        f"SELECT pg_advisory_lock{mode}(%s::int4, %s::int4)", [SERIAL_LOCK_CLASS, token]
    )
    try:
        return (yield)
    finally:
        connection.execute(
            f"SELECT pg_advisory_unlock{mode}(%s::int4, %s::int4)", [SERIAL_LOCK_CLASS, token]
        )


def pytest_sessionfinish(session: pytest.Session) -> None:
    workeroutput = getattr(session.config, "workeroutput", None)
    if workeroutput is not None:
        workeroutput["peak_rss_bytes"] = peak_rss()
        workeroutput["deselected"] = session.config.stash.get(_DESELECTED, 0)


@pytest.hookimpl(optionalhook=True)
def pytest_testnodedown(node: Any, error: object) -> None:
    output = getattr(node, "workeroutput", {})
    peak, deselected = output.get("peak_rss_bytes"), output.get("deselected")
    if isinstance(peak, int):
        node.config.stash[_WORKER_PEAKS].append(peak)
    if isinstance(deselected, int):
        node.config.stash[_WORKER_DESELECTED].append(deselected)


def pytest_deselected(items: list[pytest.Item]) -> None:
    if items:
        config = items[0].config
        config.stash[_DESELECTED] = config.stash.get(_DESELECTED, 0) + len(items)
