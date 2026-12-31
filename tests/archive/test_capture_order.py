"""Captures of one instant replay in one declared order, whatever their archive IDs."""

from datetime import timedelta
from pathlib import Path

import pytest

from kn.archive import Archive, catalog, writer
from kn.archive.ledger_model import CaptureScope
from kn.archive.model import BatchKey
from tests.archive.fixtures import AT, LIMITS, batch, capture
from tests.every_case import every_case
from tests.key_schemes import SCHEMES, archive_id

_LATER = AT + timedelta(hours=1)
# Capture time, then source, run and batch key, then the order of the commit.
EXPECTED = [
    ("space:alpha", "one", "second"),
    ("space:alpha", "one", "first"),
    ("space:alpha", "two", "only"),
    ("space:beta", "one", "z"),
    ("space:beta", "one", "a"),
    ("space:alpha", "one", "late"),
]


def _committed(root: Path) -> Archive:
    archive = Archive(root)
    for source, name, keys in (
        ("beta", "one", ("z", "a")),
        ("alpha", "two", ("only",)),
        ("alpha", "one", ("late", "second", "first")),
    ):
        archive.commit(
            batch(name, source=source),
            [capture(key=key, fetched_at=_LATER if key == "late" else AT) for key in keys],
            limits=LIMITS,
        )
    return archive


@every_case("scheme", SCHEMES)
def test_archive_and_ledger_replay_in_the_declared_order(
    scheme: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from kn.archive.ledger import FetchLedger

    def stable_id(key: BatchKey, name: str, role: str) -> str:
        return archive_id(scheme, "/".join((*key.parts(), name, role)))

    monkeypatch.setattr(catalog, "stable_id", stable_id)
    monkeypatch.setattr(writer, "stable_id", stable_id)
    archive = _committed(tmp_path / "archive")
    replayed = list(archive.iter_metadata())
    assert [(item.batch.source_id, item.batch.batch_id, item.key) for item in replayed] == EXPECTED
    ledger = FetchLedger(archive.root, tmp_path / "index")
    ledger.reindex()
    assert [row.record_id for row in ledger.query()] == [item.record_id for item in replayed]
    # A scoped reindex merges the rows it keeps with the rows it reads again.
    ledger.reindex(CaptureScope(source_id="space:alpha", since=_LATER))
    assert [row.record_id for row in ledger.query()] == [item.record_id for item in replayed]
