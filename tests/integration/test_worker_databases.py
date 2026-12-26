"""Parallel test processes: isolated worker databases, and their cleanup after a run or a kill."""

import json
import multiprocessing
import os
import re
import signal
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa

from kn.db.governance import verify
from kn.db.rebuild import rebuild
from tests.garbage_guard import nested_session_environment
from tests.integration.harness import (
    DATABASE_URL_VARIABLE,
    PASSWORD_FILE_VARIABLE,
    IntegrationDatabase,
    try_lock,
    unlock,
)
from tests.integration.worker_databases import (
    SESSION_LOCK_CLASS,
    TOKEN_VARIABLE,
    TestSession,
    WorkerDatabase,
    coordination,
    scratch_database,
    session_databases,
)

ROOT = Path(__file__).resolve().parents[2]
BARRIER_SECONDS = 120
EXIT_SECONDS = 30
NESTED_TESTS = ("tests/integration/test_harness_guard.py", "tests/integration/test_roles.py")
DESELECTED_TEST = "test_no_kn_role_can_log_in"
SESSION_LINE = re.compile(r"test databases: session ([0-9a-f]{8})")
# Opens a session, a worker clone and a test's own database, reports the token, and waits to be
# killed.
KILLED_SESSION = """
import os, sys, time
from tests.integration.harness import IntegrationDatabase
from tests.integration.worker_databases import (
    TOKEN_VARIABLE, TestSession, WorkerDatabase, scratch_database
)

base = IntegrationDatabase.from_environment(os.environ)
session = TestSession.open(base)
environ = {TOKEN_VARIABLE: f"{session.token:x}"}
WorkerDatabase.open(base, environ)
probe = scratch_database(base, "probe", environ)
probe.__enter__()
print(f"{session.token:x}", flush=True)
time.sleep(600)
"""


@pytest.fixture
def test_session(integration_database: IntegrationDatabase) -> Iterator[TestSession]:
    """A session of its own inside this test, on this process's database server."""
    session = TestSession.open(integration_database)
    try:
        yield session
    finally:
        session.close()


def _environment(database: IntegrationDatabase) -> dict[str, str]:
    return {
        "PATH": os.environ["PATH"],
        "PYTHONDONTWRITEBYTECODE": "1",
        DATABASE_URL_VARIABLE: database.conninfo,
        PASSWORD_FILE_VARIABLE: os.environ.get(PASSWORD_FILE_VARIABLE, ""),
    }


def _names(database: IntegrationDatabase, token: int) -> list[str]:
    with database.connect(autocommit=True) as connection:
        return session_databases(connection).get(token, [])


def rebuild_and_probe(
    database: IntegrationDatabase, data_dir: Path, label: str, both: Any, results: Any
) -> None:
    """One worker process: rebuild, write a probe row, and read the probe while the other holds."""
    os.environ["KN_ENVIRONMENT"] = "development"
    engine = sa.create_engine("postgresql+psycopg://", creator=database.connect)
    try:
        with engine.connect() as connection, connection.begin():
            rebuild(connection, data_dir=data_dir)
            connection.exec_driver_sql("CREATE TABLE public.isolation_probe (label text)")
            connection.execute(
                sa.text("INSERT INTO public.isolation_probe VALUES (:label)"), {"label": label}
            )
            # Both rebuilds hold their transactions, roles and grants included, at once.
            both.wait()
            rows = connection.exec_driver_sql("SELECT label FROM public.isolation_probe")
            results.put((label, [row[0] for row in rows]))
            both.wait()
    except BaseException as error:
        both.abort()
        results.put((label, repr(error)))
        raise
    finally:
        engine.dispose()


@pytest.mark.heavy
def test_two_workers_rebuild_at_once_without_failing_or_seeing_each_other(
    integration_database: IntegrationDatabase, test_session: TestSession, tmp_path: Path
) -> None:
    token = {TOKEN_VARIABLE: f"{test_session.token:x}"}
    workers = [
        WorkerDatabase.open(integration_database, dict(token), process) for process in (1, 2)
    ]
    # Processes, as pytest-xdist runs them: Alembic keeps its migration context in a global.
    context = multiprocessing.get_context("spawn")
    both = context.Barrier(len(workers), timeout=BARRIER_SECONDS)
    results = context.Queue()
    processes = []
    for number, worker in enumerate(workers):
        assert worker is not None
        label = f"worker-{number}"
        arguments = (worker.database, tmp_path / label, label, both, results)
        processes.append(context.Process(target=rebuild_and_probe, args=arguments))
    for process in processes:
        process.start()
    seen = dict(results.get(timeout=2 * BARRIER_SECONDS) for _ in processes)
    for process in processes:
        process.join(EXIT_SECONDS)
    results.close()
    for worker in workers:
        assert worker is not None
        worker.__exit__(None, None, None)

    assert seen == {"worker-0": ["worker-0"], "worker-1": ["worker-1"]}
    assert [process.exitcode for process in processes] == [0, 0]
    assert _names(integration_database, test_session.token) == [
        f"kn_test_{test_session.token:08x}_template"
    ]


@pytest.mark.heavy
def test_the_databases_of_a_killed_session_are_dropped_at_the_next_start(
    integration_database: IntegrationDatabase,
) -> None:
    with nested_session_environment() as nested_tmp:
        child = subprocess.Popen(
            [sys.executable, "-c", KILLED_SESSION],
            env={**_environment(integration_database), **nested_tmp, "PYTHONPATH": str(ROOT)},
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            text=True,
        )
        assert child.stdout is not None
        token = int(child.stdout.readline(), 16)
        os.kill(child.pid, signal.SIGKILL)
        child.wait(EXIT_SECONDS)
        child.stdout.close()
    left = _names(integration_database, token)
    assert len(left) == 3
    # The server ends the killed client's backend, and with it the session lock, shortly after.
    with coordination(integration_database).connect(autocommit=True) as connection:
        deadline = time.monotonic() + EXIT_SECONDS
        while not try_lock(connection, SESSION_LOCK_CLASS, token):
            assert time.monotonic() < deadline, "the killed session still holds its lock"
            time.sleep(0.1)
        unlock(connection, SESSION_LOCK_CLASS, token)

    session = TestSession.open(integration_database)
    session.close()

    assert sorted(left) == sorted(set(session.dropped) & set(left))
    assert _names(integration_database, token) == []


@pytest.mark.heavy
def test_a_passing_parallel_session_leaves_no_database(
    integration_database: IntegrationDatabase, tmp_path: Path
) -> None:
    arguments = ["-n", "2", "-k", f"not {DESELECTED_TEST}", f"--run-evidence={tmp_path}"]
    with nested_session_environment() as nested_tmp:
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", *arguments, *NESTED_TESTS],
            env={**_environment(integration_database), **nested_tmp},
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=False,
        )

    assert result.returncode == 0, result.stdout + result.stderr
    match = SESSION_LINE.search(result.stdout)
    assert match, result.stdout
    assert " passed" in result.stdout
    assert _names(integration_database, int(match[1], 16)) == []
    (record,) = tmp_path.glob("*/run.json")
    outcomes = json.loads(record.read_text(encoding="ascii"))["outcomes"]
    assert outcomes["deselected"] == 1 and outcomes["failed"] == 0


def test_a_test_database_is_named_under_the_session_and_dropped_after_the_test(
    integration_database: IntegrationDatabase, test_session: TestSession
) -> None:
    environ = {TOKEN_VARIABLE: f"{test_session.token:x}"}
    with scratch_database(integration_database, "probe", environ) as name:
        assert name.startswith(f"kn_test_{test_session.token:08x}_probe_")
        assert _names(integration_database, test_session.token) == [name]
        with integration_database.connect(dbname=name) as connection:
            assert connection.execute("SELECT current_database()").fetchone() == (name,)
    assert _names(integration_database, test_session.token) == []


def test_a_governed_test_database_holds_the_verified_schemas(
    integration_database: IntegrationDatabase,
) -> None:
    with scratch_database(integration_database, "governed", governed=True) as name:
        engine = sa.create_engine(
            "postgresql+psycopg://", creator=lambda: integration_database.connect(dbname=name)
        )
        try:
            with engine.connect() as connection:
                verify(connection)
        finally:
            engine.dispose()
