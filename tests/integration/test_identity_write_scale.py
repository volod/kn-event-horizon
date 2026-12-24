"""Measure the normal PostgreSQL submit path after a bulk journal replay."""

import logging
from pathlib import Path
from statistics import median
from time import perf_counter

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts.model import canonical
from kn.db.rebuild import rebuild
from kn.identity.events import Event
from kn.identity.journal import Journal
from kn.identity.matching.ingest import submit
from kn.identity.matching.observe import Key, Observation, Reading
from kn.identity.model import SourceKey
from tests.identity.fixtures import NOW
from tests.identity.test_matching import profile
from tests.identity.test_replay_scale import _next, _payloads
from tests.integration.harness import IntegrationDatabase
from tests.integration.worker_databases import scratch_database

_LOG = logging.getLogger(__name__)

SIZES = (5_000, 50_000)
SAMPLES = 5
MAX_RATIO = 2


@pytest.mark.heavy
@pytest.mark.serial
def test_postgresql_submit_cost_stays_flat(
    integration_database: IntegrationDatabase,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger=__name__)
    monkeypatch.setenv("KN_ENVIRONMENT", "development")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    with scratch_database(integration_database, "write_scale") as name:
        engine = sa.create_engine(
            "postgresql+psycopg://", creator=lambda: integration_database.connect(dbname=name)
        )
        try:
            with engine.connect() as connection:
                _measure(connection, tmp_path)
        finally:
            engine.dispose()


def _measure(connection: Connection, data_dir: Path) -> None:
    config = profile()
    journal = Journal(data_dir)
    journal.path.parent.mkdir(exist_ok=True)
    timings = []
    for size in SIZES:
        # Each point starts with precisely the requested number of objects. Preload using
        # the normal rebuild path so the baseline can be run without 50,000 quadratic writes.
        previous: Event | None = None
        with journal.path.open("w", encoding="ascii") as stream:
            for number in range(1, size + 1):
                for payload in _payloads(number):
                    previous = _next(previous, payload)
                    stream.write(canonical(previous.model_dump(mode="json")) + "\n")
        # Commit the load, as callers do. PostgreSQL keeps the fired foreign key events of an open
        # transaction and walks all of them at each check, so an uncommitted load of the whole
        # registry would add its own size to every submit.
        with connection.begin():
            rebuild(connection, data_dir=journal.data_dir)
        samples = []
        cold = 0.0
        for sample in range(SAMPLES + 1):
            number = size + sample + 1
            incoming = Observation(
                record=SourceKey(source="fixture:submit", key=str(number)),
                version="1",
                observed_at=NOW,
                authoritative=(Key(namespace="lei", issuer="fixture:lei", value=f"{number:020d}"),),
                attributes=(Reading(field_id="organization.name", value=f"Fixture {number}"),),
            )
            with connection.begin():
                start = perf_counter()
                receipt = submit(
                    connection,
                    journal,
                    config,
                    incoming,
                    actor="engine:fixture",
                    evidence="archive:fixture",
                )
                elapsed = perf_counter() - start
            assert receipt.match.decision == "mint"
            if sample:
                samples.append(elapsed)
            else:
                cold = elapsed
        timings.append(median(samples))
        _LOG.info(
            "%d objects: cold %.6fs, warm median %.6fs, samples %s",
            size,
            cold,
            timings[-1],
            samples,
        )
    ratio = timings[1] / timings[0]
    _LOG.info("50,000/5,000 submit ratio: %.3f", ratio)
    assert ratio <= MAX_RATIO
