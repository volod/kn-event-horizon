"""Check warm PostgreSQL writes after a committed bulk load. Times are diagnostic only."""

import logging
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from hashlib import file_digest
from pathlib import Path
from time import perf_counter, thread_time

import pytest
import sqlalchemy as sa
from pydantic import TypeAdapter
from pydantic_core import PydanticSerializationError
from sqlalchemy.engine import Connection, Engine

from kn.db.rebuild import rebuild
from kn.identity import state, store
from kn.identity.events import Event
from kn.identity.journal import Journal, LockedJournal
from tests.identity.work_counter import CountedList, Work
from tests.identity.write_cost import Cost, extra, growth, measure, report
from tests.integration.test_identity_reference_check import _prepare_submit, _submit, _write_journal

_LOG = logging.getLogger(__name__)

SIZES = (5_000, 50_000)
SMALL_SIZES = (500, 1_500)
SAMPLES = 5
READS = sa.text(
    "SELECT n.nspname || '.' || c.relname AS name, pg_stat_get_xact_numscans(c.oid) AS scans, "
    "pg_stat_get_xact_tuples_returned(c.oid) AS rows, "
    "pg_stat_get_xact_blocks_fetched(c.oid) AS blocks "
    "FROM pg_class AS c JOIN pg_namespace AS n ON n.oid = c.relnamespace "
    "WHERE n.nspname !~ '^(pg_|information_schema)' AND c.relkind IN ('r', 'i')"
)
RELATION_COUNTS = ("scans", "rows", "blocks")
type Plant = Callable[[Connection, LockedJournal], object]


def _reads(connection: Connection) -> dict[str, Counter[str]]:
    rows = connection.execute(READS).all()
    return {
        name: Counter({row.name: int(getattr(row, name)) for row in rows})
        for name in RELATION_COUNTS
    }


@contextmanager
def _statements(connection: Connection) -> Iterator[Counter[str]]:
    statements: Counter[str] = Counter()

    def reject(*_: object) -> None:
        raise AssertionError("A second connection escapes the submit transaction statistics")

    def record(current: Connection, context: object, sql: str, *args: object) -> None:
        if current is not connection:
            reject()
        statements[" ".join(sql.split())] += 1

    engine = connection.engine
    sa.event.listen(engine, "checkout", reject)
    try:
        sa.event.listen(engine, "before_cursor_execute", record)
        try:
            yield statements
        finally:
            sa.event.remove(engine, "before_cursor_execute", record)
    finally:
        sa.event.remove(engine, "checkout", reject)


def _cost(
    connection: Connection, journal: Journal, number: int, phase: str = "after ANALYZE"
) -> Cost:
    work = Work()
    assert journal._cached is not None, "Warm submit has no cached state"
    watched = work.watch(journal._cached[1]).events
    assert isinstance(watched, CountedList) and watched.work is work, "Unwatched event history"
    run = _prepare_submit(connection, journal, number)
    with connection.begin():
        before = _reads(connection)
        try:
            with _statements(connection) as statements, work.counted(files=True):
                run()
        except PydanticSerializationError as error:
            if "Counted" not in str(error):
                raise
            raise AssertionError(
                "Native serialization attempted on guarded identity history"
            ) from error
        after = _reads(connection)
    assert journal._cached is not None and journal._cached[1].events is watched, (
        "Warm history replaced"
    )
    assert statements and work.steps, "Missing SQL or KN instrumentation"
    sources = {name: after[name] - before[name] for name in RELATION_COUNTS}
    sources |= {
        "statements": statements,
        "steps": work.steps_run,
        "elements": work.elements_read,
        "file_bytes": Counter({"files": work.file_bytes}),
    }
    return measure(sources, phase)


def _load(connection: Connection, journal: Journal, size: int) -> None:
    _write_journal(journal, size)
    # Commit the load, as callers do. PostgreSQL keeps the fired foreign key events of an open
    # transaction and walks all of them at each check, so an uncommitted load of the whole
    # registry would add its own size to every submit.
    with connection.begin():
        rebuild(connection, data_dir=journal.data_dir)


def _analyze(connection: Connection) -> None:
    with connection.begin():
        for table in store.contract().tables:
            connection.exec_driver_sql(f'ANALYZE identity."{table.name}"')


def _samples(
    connection: Connection, journal: Journal, first: int, count: int, phase: str = "after ANALYZE"
) -> list[Cost]:
    return [_cost(connection, journal, first + number, phase) for number in range(count)]


def _unwrapped(connection: Connection, journal: Journal, size: int) -> None:
    # Exercise real built-ins and log an ordinary warm submit outside the instrumentation.
    with connection.begin():
        _submit(connection, journal, size + 1)
    run = _prepare_submit(connection, journal, size + 2)
    with connection.begin():
        wall, cpu = perf_counter(), thread_time()
        run()
        elapsed, used = perf_counter() - wall, thread_time() - cpu
    _LOG.info(
        "%d objects, unwrapped warm submit %.3f ms wall, %.3f ms client CPU",
        size,
        elapsed * 1000,
        used * 1000,
    )


@pytest.fixture
def engine(committed_engine: Engine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Engine:
    """These tests commit, as callers of submit do."""
    monkeypatch.setenv("KN_ENVIRONMENT", "development")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    return committed_engine


@pytest.mark.heavy
def test_postgresql_submit_work_stays_flat(
    engine: Engine, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger=__name__)
    costs = []
    with engine.connect() as connection:
        for size in SIZES:
            journal = Journal(tmp_path)
            _load(connection, journal, size)
            _unwrapped(connection, journal, size)
            # Autovacuum can analyze the tables at any moment, so measure both kinds of plans.
            samples = _samples(connection, journal, size + 3, SAMPLES, "before ANALYZE")
            _analyze(connection)
            samples += _samples(connection, journal, size + 3 + SAMPLES, SAMPLES)
            _LOG.info("%d objects: %s", size, samples)
            costs.append(samples)
    small, large = costs
    assert growth(small, large) == set(), report(small, large)


def _scan(connection: Connection, _: LockedJournal) -> object:
    return connection.scalar(sa.text("SELECT count(state) FROM identity.objects"))


def _replay(_: Connection, locked: LockedJournal) -> object:
    return state.replay(locked.state.events)


def _copy(_: Connection, locked: LockedJournal) -> object:
    return locked.state.events[:]


def _read_file(_: Connection, locked: LockedJournal) -> object:
    locked.stream.seek(0)
    return file_digest(locked.stream, "sha256")


def test_work_that_grows_with_the_registry_is_found(
    engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The same counters stay flat for the normal write and grow for a planted regression."""
    plants: dict[str, tuple[Plant, set[str]]] = {
        "table scan": (_scan, {"rows"}),
        "journal replay": (_replay, {"steps", "elements"}),
        "journal copy": (_copy, {"elements"}),
        "journal file": (_read_file, {"file_bytes"}),
    }
    costs: dict[str, list[list[Cost]]] = {name: [] for name in plants}
    normal = []
    restore = store.restore
    with engine.connect() as connection:
        for size in SMALL_SIZES:
            journal = Journal(tmp_path)
            _load(connection, journal, size)
            _analyze(connection)
            with connection.begin():
                _submit(connection, journal, size + 1)
            baseline = _cost(connection, journal, size + 2)
            normal.append([baseline])
            for position, (name, (plant, _)) in enumerate(plants.items()):

                def planted(
                    connection: Connection, locked: LockedJournal, count: int, plant: Plant = plant
                ) -> None:
                    restore(connection, locked, count)
                    plant(connection, locked)

                with monkeypatch.context() as patched:
                    patched.setattr(store, "restore", planted)
                    cost = _cost(connection, journal, size + 3 + position)
                    costs[name].append([extra(cost, baseline)])
            # A refused operation can leave a durable suffix. Use it only after the last sample.
            refusal, reason = (
                (_other_session, "second connection")
                if size == SMALL_SIZES[0]
                else (_serialize, "Native serialization")
            )
            with monkeypatch.context() as patched:
                patched.setattr(store, "restore", refusal)
                with pytest.raises(AssertionError, match=reason):
                    _cost(connection, journal, size + 3 + len(plants))
    assert growth(*normal) == set(), report(*normal)
    for name, grown in costs.items():
        # A scan of a small table can stay below the block limit.
        assert growth(*grown) - {"blocks"} == plants[name][1], (
            f"{name} expected {plants[name][1]}: {report(*grown)}"
        )
    # A failure names what grew.
    assert "  identity.objects: " in report(*costs["table scan"])
    assert "  identity/state.py State.apply: " in report(*costs["journal replay"])
    assert "  events: " in report(*costs["journal copy"])
    assert "  files: " in report(*costs["journal file"])


def _other_session(connection: Connection, locked: LockedJournal, _count: int) -> object:
    with connection.engine.connect() as other:
        return _scan(other, locked)


def _serialize(_: Connection, locked: LockedJournal, _count: int) -> object:
    return TypeAdapter(list[Event]).dump_json(
        locked.state.events, include={"__all__": {"event_id"}}
    )
