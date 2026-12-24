"""The rows a submit reads to check its foreign keys, counted instead of timed."""

from collections import Counter
from collections.abc import Iterator
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import IntegrityError

from kn.contracts.model import canonical
from kn.db.rebuild import rebuild
from kn.identity import store
from kn.identity.journal import Journal
from kn.identity.matching.ingest import submit
from kn.identity.matching.observe import Key, Observation, Reading
from kn.identity.model import SourceKey
from kn.identity.projection import Value
from tests.identity.fixtures import NOW
from tests.identity.test_matching import profile
from tests.identity.test_replay_scale import _next, _payloads
from tests.integration.harness import IntegrationDatabase
from tests.integration.worker_databases import scratch_database

# One page per table, so PostgreSQL plans a sequential scan of each referenced table.
SMALL = 10
# PostgreSQL can keep one plan for all values after five executions with their own plans.
WARM_SUBMITS = 8
GROWN = 2_000
REGISTRY = 50_000
# Rows read by sequential scans count on the table, index entries on the index.
READS = sa.text(
    "SELECT c.relname, c.relkind::text, pg_stat_get_xact_numscans(c.oid), "
    "pg_stat_get_xact_tuples_returned(c.oid) "
    "FROM pg_class AS c JOIN pg_namespace AS n ON n.oid = c.relnamespace "
    "WHERE n.nspname = 'identity' AND c.relkind IN ('r', 'i')"
)


@pytest.fixture
def engine(
    integration_database: IntegrationDatabase, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[Engine]:
    """A database of its own: these tests commit, as callers of submit do."""
    monkeypatch.setenv("KN_ENVIRONMENT", "development")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    with scratch_database(integration_database, "reference_check") as name:
        result = sa.create_engine(
            "postgresql+psycopg://", creator=lambda: integration_database.connect(dbname=name)
        )
        try:
            yield result
        finally:
            result.dispose()


def _write_journal(journal: Journal, size: int) -> None:
    previous = None
    journal.path.parent.mkdir(exist_ok=True)
    with journal.path.open("w", encoding="ascii") as stream:
        for number in range(1, size + 1):
            for payload in _payloads(number):
                previous = _next(previous, payload)
                stream.write(canonical(previous.model_dump(mode="json")) + "\n")


def _submit(connection: Connection, journal: Journal, number: int) -> None:
    incoming = Observation(
        record=SourceKey(source="fixture:submit", key=str(number)),
        version="1",
        observed_at=NOW,
        authoritative=(Key(namespace="lei", issuer="fixture:lei", value=f"{number:020d}"),),
        attributes=(Reading(field_id="organization.name", value=f"Fixture {number}"),),
    )
    receipt = submit(
        connection,
        journal,
        profile(),
        incoming,
        actor="engine:fixture",
        evidence="archive:fixture",
    )
    assert receipt.match.decision == "mint"


def _cache_small_plans(connection: Connection, data_dir: Path) -> None:
    """Check references on a small registry with current statistics, as a new deployment does."""
    small = Journal(data_dir)
    _write_journal(small, SMALL)
    with connection.begin():
        rebuild(connection, data_dir=data_dir)
        for table in store.contract().tables:
            # A background ANALYZE during the test would hide a plan that outlived its table size.
            connection.exec_driver_sql(
                f'ALTER TABLE identity."{table.name}" SET (autovacuum_enabled = off)'
            )
            connection.exec_driver_sql(f'ANALYZE identity."{table.name}"')
    for number in range(WARM_SUBMITS):
        with connection.begin():
            _submit(connection, small, REGISTRY * 2 + number)


def _grow(engine: Engine, data_dir: Path, size: int) -> None:
    """Another session loads the registry. Its tables stay, so no cached plan is invalidated."""
    journal = Journal(data_dir)
    _write_journal(journal, size)
    with engine.connect() as connection, connection.begin():
        connection.exec_driver_sql("DELETE FROM identity.lifecycle_events")
        store.replay(connection, journal)


def _reads(connection: Connection) -> tuple[Counter[str], Counter[str]]:
    scans: Counter[str] = Counter()
    entries: Counter[str] = Counter()
    for name, kind, count, rows in connection.execute(READS):
        if kind == "r":
            scans[name] = count
        else:
            entries[name] = rows
    return scans, entries


@pytest.mark.parametrize("size", [GROWN, pytest.param(REGISTRY, marks=pytest.mark.heavy)])
def test_reference_checks_read_only_the_referenced_rows(
    engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, size: int
) -> None:
    check = store._check_references
    measured = []

    def counted(connection: Connection, model: sa.MetaData) -> None:
        scans, entries = _reads(connection)
        check(connection, model)
        after_scans, after_entries = _reads(connection)
        measured.append((after_scans - scans, after_entries - entries))

    with engine.connect() as connection:
        _cache_small_plans(connection, tmp_path)
        _grow(engine, tmp_path, size)
        monkeypatch.setattr(store, "_check_references", counted)
        with connection.begin():
            _submit(connection, Journal(tmp_path), size + 1)
    ((scans, entries),) = measured
    assert scans == Counter()
    # One entry per reference of the new event, record, match, object, link and holding rows.
    assert entries == Counter(
        pk_lifecycle_events=11, pk_source_records=3, pk_objects=3, pk_matches=1
    )


def test_dangling_reference_is_refused_in_the_submit_transaction(
    engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write = store._write_rows

    def without_records(
        connection: Connection, table: sa.Table, content: list[dict[str, Value]]
    ) -> None:
        if table.name != "source_records":
            write(connection, table, content)

    objects = sa.text("SELECT count(*) FROM identity.objects")
    with engine.connect() as connection:
        _cache_small_plans(connection, tmp_path)
        _grow(engine, tmp_path, GROWN)
        journal = Journal(tmp_path)
        with connection.begin():
            with monkeypatch.context() as patched:
                patched.setattr(store, "_write_rows", without_records)
                with pytest.raises(IntegrityError, match="violates foreign key constraint"):
                    _submit(connection, journal, GROWN + 1)
            # Refused by the submit itself: its rows are gone while the caller's transaction is open.
            assert connection.scalar(objects) == GROWN
        with connection.begin():
            _submit(connection, journal, GROWN + 1)
            assert connection.scalar(objects) == GROWN + 1
