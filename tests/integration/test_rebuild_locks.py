"""The order of locks of a rebuild: ANALYZE, KN writers and readers cannot end it with a deadlock."""

import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection, Engine

from kn.db import rebuild as module
from kn.db.connection import read_transaction
from kn.db.platform import LOCK_NAMESPACE
from kn.engine.attempts import source_lock
from kn.identity import store as identity_store
from kn.identity.journal import Journal
from kn.interchange import importer
from kn.interchange.export.query import read_snapshot
from kn.interchange.load import load
from kn.quality.project_root import discover_project_root
from kn.review import store as review_store
from tests.identity.fixtures import KEY, NOW
from tests.integration.fast_rebuild import FastRebuild, install
from tests.integration.ingestion_fixtures import STREAM
from tests.integration.reader_commands import (
    READERS,
    Command,
    after_first_read,
    configured,
    prepare_rows,
    review_decide,
    source_status,
)
from tests.integration.test_interchange_import import _organization, _sealed
from tests.interchange.builders import ORG
from tests.interchange.supply_package import PRODUCER

ANALYZED = "system.source_catalogue"
WAIT_SECONDS = 60
POLL_SECONDS = 0.02
LOCK_TIMEOUT = "5s"

type Start = Callable[[], None]


@pytest.fixture
def rebuilt(committed_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Engine:
    monkeypatch.setenv("KN_ENVIRONMENT", "development")
    monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", str(tmp_path / "archive"))
    monkeypatch.setenv("KN_RAW_INDEX_DIR", str(tmp_path / "index"))
    with committed_engine.begin() as connection:
        module.rebuild(connection, data_dir=tmp_path)
    _fill(committed_engine, tmp_path)
    return committed_engine


def _pid(connection: Connection) -> int:
    return int(connection.connection.driver_connection.info.backend_pid)  # type: ignore[union-attr]


def _wait_until_blocked(engine: Engine, pid: int, work: Future[None]) -> None:
    """Return when another session holds a lock that this backend waits for."""
    deadline = time.monotonic() + WAIT_SECONDS
    query = sa.select(sa.func.cardinality(sa.func.pg_blocking_pids(pid)))
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as observer:
        while not observer.scalar(query):
            if work.done():
                work.result()
                raise AssertionError("the statement finished without waiting")
            assert time.monotonic() < deadline, "the statement never waited for a lock"
            time.sleep(POLL_SECONDS)


@pytest.mark.parametrize("kind", ["full", "fast"])
def test_an_analyze_that_starts_after_the_grants_cannot_deadlock_with_the_rebuild(
    committed_engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    """`ANALYZE` locks its table and then waits for the catalog row that the grants changed."""
    monkeypatch.setenv("KN_ENVIRONMENT", "development")
    fast = FastRebuild()
    install(monkeypatch, fast)
    if kind == "fast":  # The first rebuild is a full one, which the later ones compare with.
        with committed_engine.begin() as connection:
            module.rebuild(connection, data_dir=tmp_path)
    fast.counts.update(fast=0, full=0)
    apply_platform = module.apply_platform
    analyses: list[Future[None]] = []

    def analyze(connection: Connection) -> None:
        connection.exec_driver_sql(f"ANALYZE {ANALYZED}")

    with (
        ThreadPoolExecutor(max_workers=1) as pool,
        committed_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as other,
    ):

        def grant_then_analyze(connection: Connection) -> None:
            apply_platform(connection)
            analyses.append(pool.submit(analyze, other))
            _wait_until_blocked(committed_engine, _pid(other), analyses[-1])

        monkeypatch.setattr(module, "apply_platform", grant_then_analyze)
        with committed_engine.begin() as connection:
            module.rebuild(connection, data_dir=tmp_path)
        analyses[-1].result(timeout=WAIT_SECONDS)
    assert fast.counts == {"fast": 0, "full": 0} | {kind: 1}


def _mint(connection: Connection, data: Path) -> None:
    identity_store.apply(
        connection,
        Journal(data),
        lambda locked: locked.mint(
            KEY,
            "core.organization",
            occurred_at=NOW,
            actor="engine:test",
            reason="First sight",
            evidence="archive:test",
        ),
    )


def _identity_writer(connection: Connection, data: Path, start: Start) -> None:
    with connection.begin():
        identity_store.lock(connection)
        start()
        _mint(connection, data)


def _review_writer(connection: Connection, data: Path, start: Start) -> None:
    with connection.begin():
        review_store.lock(connection)
        start()
        connection.execute(review_store.decision_table().delete())


def _engine_run(connection: Connection, data: Path, start: Start) -> None:
    """A source run holds the platform lock in shared mode before it takes the identity lock."""
    with source_lock(connection, STREAM):
        start()
        with connection.begin():
            _mint(connection, data)


def _package(data: Path) -> Path:
    path = data / "package.zip"
    path.write_bytes(_sealed(load(discover_project_root()), _organization(ORG, "Alpha")))
    return path


def _package_import(connection: Connection, data: Path, start: Start) -> None:
    path = _package(data)
    plan = importer.plan_import
    imports: list[None] = []

    def plan_during_rebuild(*args: Any, **options: Any) -> Any:
        imports.append(None)
        if len(imports) == 1:  # The rebuild replays the package and plans it again.
            start()
        return plan(*args, **options)

    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(importer, "plan_import", plan_during_rebuild)
        importer.import_package(path, data, connection=connection, producer=PRODUCER)


def _running_analyze(connection: Connection, data: Path, start: Start) -> None:
    with connection.begin():
        connection.exec_driver_sql(f"ANALYZE {ANALYZED}")
        start()


def _reader(command: Command) -> Callable[[Connection, Path, Start], None]:
    """The rebuild starts after the command read its first table and before it reads the next."""

    def session(connection: Connection, data: Path, start: Start) -> None:
        engine = connection.engine
        _fill(engine, data)
        with configured(engine, data), after_first_read(engine, start):
            command(engine, data)

    session.__name__ = command.__name__
    return session


def _fill(engine: Engine, data: Path) -> None:
    """One organization that an export accepts, and the rows that the reader commands name."""
    with engine.connect() as connection:
        importer.import_package(_package(data), data, connection=connection, producer=PRODUCER)
    prepare_rows(engine, data)


@pytest.mark.parametrize(
    "session",
    [
        _identity_writer,
        _review_writer,
        _engine_run,
        _package_import,
        _running_analyze,
        *(_reader(command) for command in READERS),
    ],
)
def test_a_rebuild_waits_for_a_running_session_and_both_finish(
    committed_engine: Engine,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    session: Callable[[Connection, Path, Start], None],
) -> None:
    monkeypatch.setenv("KN_ENVIRONMENT", "development")
    monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", str(tmp_path / "archive"))
    monkeypatch.setenv("KN_RAW_INDEX_DIR", str(tmp_path / "index"))
    with committed_engine.begin() as connection:
        module.rebuild(connection, data_dir=tmp_path)
    rebuilds: list[Future[None]] = []

    def rebuild(connection: Connection) -> None:
        with connection.begin():
            module.rebuild(connection, data_dir=tmp_path)

    with (
        ThreadPoolExecutor(max_workers=1) as pool,
        committed_engine.connect() as other,
        committed_engine.connect() as connection,
    ):

        def start() -> None:
            rebuilds.append(pool.submit(rebuild, other))
            _wait_until_blocked(committed_engine, _pid(other), rebuilds[-1])

        session(connection, tmp_path, start)
        rebuilds[-1].result(timeout=WAIT_SECONDS)
    # The rebuild came last, so it restored from the journal what the session wrote.
    with committed_engine.connect() as connection:
        stored = connection.scalar(sa.text("SELECT count(*) FROM identity.objects"))
    assert stored == len(Journal(tmp_path).state().objects)


def test_a_rebuild_that_waits_for_a_source_status_has_locked_no_table(
    rebuilt: Engine, tmp_path: Path
) -> None:
    """Its one statement locks the tables in the order of the rebuild, which only their names give."""
    held: list[int | None] = []

    def rebuild(connection: Connection) -> None:
        with connection.begin():
            module.rebuild(connection, data_dir=tmp_path)

    with ThreadPoolExecutor(max_workers=1) as pool, rebuilt.connect() as other:
        rebuilds: list[Future[None]] = []

        def start() -> None:
            rebuilds.append(pool.submit(rebuild, other))
            _wait_until_blocked(rebuilt, _pid(other), rebuilds[-1])
            query = sa.text(
                "SELECT count(*) FROM pg_locks"
                " WHERE pid = :pid AND mode = 'AccessExclusiveLock' AND granted"
            )
            with rebuilt.connect() as observer:
                held.append(observer.scalar(query, {"pid": _pid(other)}))

        with configured(rebuilt, tmp_path), after_first_read(rebuilt, start):
            source_status(rebuilt, tmp_path)
        rebuilds[-1].result(timeout=WAIT_SECONDS)
    assert held == [0]


def test_an_export_that_waits_for_a_rebuild_reads_the_rebuilt_rows(
    rebuilt: Engine, tmp_path: Path
) -> None:
    """A repeatable snapshot taken before the wait would not see the rows of the new tables."""
    pids: list[int] = []

    def read() -> int:
        with rebuilt.connect() as connection:  # The pool gives the same session again.
            pids.append(_pid(connection))
        with read_transaction(
            rebuilt, isolation_level="REPEATABLE READ", postgresql_readonly=True
        ) as connection:
            assert _pid(connection) == pids[-1]
            return len(read_snapshot(connection, "internal").objects)

    with ThreadPoolExecutor(max_workers=1) as pool:
        with rebuilt.begin() as connection:
            module.rebuild(connection, data_dir=tmp_path)
            export = pool.submit(read)
            while not pids:
                time.sleep(POLL_SECONDS)
            _wait_until_blocked(rebuilt, pids[-1], export)  # type: ignore[arg-type]
        assert export.result(timeout=WAIT_SECONDS) == len(Journal(tmp_path).state().objects) == 1


def test_readers_and_a_source_run_share_the_platform_lock(rebuilt: Engine, tmp_path: Path) -> None:
    """A session that waits for another one fails at the lock timeout."""

    def limit(connection: Any, _record: Any) -> None:
        connection.execute(f"SET lock_timeout = '{LOCK_TIMEOUT}'")
        connection.commit()

    rebuilt.dispose()  # The pool keeps no session without the timeout.
    sa.event.listen(rebuilt, "connect", limit)
    with (
        rebuilt.connect() as connection,
        source_lock(connection, STREAM),
        read_transaction(rebuilt) as reader,
        configured(rebuilt, tmp_path),
    ):
        read_snapshot(reader, "internal")
        for command in (*READERS, source_status):
            command(rebuilt, tmp_path)
    with read_transaction(rebuilt) as reader, rebuilt.connect() as connection:
        read_snapshot(reader, "internal")
        _engine_run(connection, tmp_path, lambda: None)


def test_a_failed_reader_and_an_open_prompt_hold_no_lock(rebuilt: Engine, tmp_path: Path) -> None:
    free: list[bool | None] = []
    # A session of its own: the pool would lend the session of the reader, which is never refused.
    with rebuilt.connect() as outsider:

        def probe() -> None:
            with outsider.begin():
                lock = sa.func.pg_try_advisory_xact_lock(LOCK_NAMESPACE, 0)
                free.append(outsider.scalar(sa.select(lock)))

        with read_transaction(rebuilt):
            probe()
        with pytest.raises(sa.exc.ProgrammingError), read_transaction(rebuilt) as connection:
            connection.execute(sa.text("SELECT * FROM identity.no_such_table"))
        probe()
        with configured(rebuilt, tmp_path):
            review_decide(rebuilt, tmp_path, probe)
    assert free == [False, True, True]
