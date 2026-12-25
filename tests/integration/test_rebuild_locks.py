"""The order of locks of a rebuild: ANALYZE and KN writers cannot end it with a deadlock."""

import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection, Engine

from kn.db import rebuild as module
from kn.engine.attempts import source_lock
from kn.identity import store as identity_store
from kn.identity.journal import Journal
from kn.interchange import importer
from kn.interchange.load import load
from kn.quality.project_root import discover_project_root
from kn.review import store as review_store
from tests.identity.fixtures import KEY, NOW
from tests.integration.fast_rebuild import FastRebuild, install
from tests.integration.ingestion_fixtures import STREAM
from tests.integration.test_interchange_import import _organization, _sealed
from tests.interchange.builders import ORG
from tests.interchange.supply_package import PRODUCER

ANALYZED = "system.source_catalogue"
WAIT_SECONDS = 60
POLL_SECONDS = 0.02

type Start = Callable[[], None]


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


def _package_import(connection: Connection, data: Path, start: Start) -> None:
    path = data / "package.zip"
    path.write_bytes(_sealed(load(discover_project_root()), _organization(ORG, "Alpha")))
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


@pytest.mark.parametrize(
    "session", [_identity_writer, _review_writer, _engine_run, _package_import, _running_analyze]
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
