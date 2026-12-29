"""A withdrawn reading leaves the export with its fact, not only after the next rebuild."""

from pathlib import Path

import pytest
from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.archive.sweep import RetentionPolicy
from kn.contracts.model import canonical
from kn.engine.retention import enforce_retention
from kn.identity.journal import Journal
from kn.interchange.export.observations import WITHDRAWN_CONDITIONS
from kn.interchange.export.query import read_snapshot
from kn.interchange.field_values import fetched_at
from tests.integration.stated_source import SOURCE, Record, StatedSource, ready_source
from tests.integration.test_stated_observations import (
    FIRST,
    SECOND,
    THIRD,
    A,
    _archived,
    _emptied_without_conditions,
    objects,
    reading,
    readings,
)

PLAIN, HELD = ("stock.quantity", "{}"), ("stock.quantity", canonical(A))
ENDED = RetentionPolicy.model_validate({"sources": {SOURCE: {"withdraw": True}}})


@pytest.fixture
def source(
    seeded_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> StatedSource:
    found = ready_source(seeded_connection, monkeypatch, tmp_path)
    found.load(*objects(), reading("stock.quantity", 3, {}, FIRST))
    return found


def _withdraw(source: StatedSource, stated: Record, *later: Record) -> None:
    """Load one reading from an archived capture, then later ones, and end its retention."""
    archive = Archive.configured()
    source.load(stated, capture=_archived(archive))
    withdrawn = source.deliveries[-1]
    if later:
        source.load(*later)
    journal, at = Journal(source.data), fetched_at(THIRD)
    report = enforce_retention(source.connection, archive, journal, at, ENDED)
    assert report["claims_updated"] == 1
    # The source no longer has the value to deliver at a rebuild.
    source.deliveries.remove(withdrawn)


def test_a_withdrawn_reading_leaves_the_next_export(source: StatedSource) -> None:
    _withdraw(source, reading("stock.quantity", 40, A, FIRST))
    assert readings(source.connection) == {PLAIN: 3}
    source.rebuild()
    assert readings(source.connection) == {PLAIN: 3}


def test_a_retained_successor_of_a_withdrawn_reading_stays(source: StatedSource) -> None:
    later = reading("stock.quantity", 55, A, SECOND)
    _withdraw(source, reading("stock.quantity", 40, A, FIRST), later)
    assert readings(source.connection) == {PLAIN: 3, HELD: 55}
    source.rebuild()
    assert readings(source.connection) == {PLAIN: 3, HELD: 55}


def test_a_withdrawn_correction_does_not_return_the_value_that_it_replaced(
    source: StatedSource,
) -> None:
    """A rebuild still returns the value 12: the planned task `withdrawn-evidence-rebuild` owns it."""
    source.load(reading("stock.quantity", 12, A, FIRST))
    _withdraw(source, reading("stock.quantity", 40, A, SECOND))
    assert readings(source.connection) == {PLAIN: 3}


def test_the_conditions_of_a_withdrawn_value_leave_the_export_with_it(
    source: StatedSource,
) -> None:
    _withdraw(source, reading("stock.quantity", 40, A, FIRST), _emptied_without_conditions())
    live = readings(source.connection)
    assert live == {PLAIN: 3, ("stock.kind", canonical(A)): "on_hand"}
    omitted = read_snapshot(source.connection, "internal").omissions
    assert [(item.reason, item.field_id) for item in omitted] == [
        (WITHDRAWN_CONDITIONS, "stock.quantity")
    ]
    source.rebuild()
    assert readings(source.connection) == live
