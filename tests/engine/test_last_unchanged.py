"""The file that keeps when a source last showed what KN already holds."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from kn.archive.model import ArchiveError, BatchKey
from kn.engine.last_unchanged import last_unchanged, record_unchanged, unchanged_path

SOURCE = "space:fixture"
FEBRUARY, MARCH, APRIL = (datetime(2026, month, 1, tzinfo=UTC) for month in (2, 3, 4))


def _batch(run_id: str = "january", source_id: str = SOURCE) -> BatchKey:
    return BatchKey(domain="space", source_id=source_id, run_id=run_id, batch_id="snapshot")


def test_the_latest_time_of_the_last_loaded_batch_is_kept(tmp_path: Path) -> None:
    assert last_unchanged(tmp_path, _batch()) is None
    # The clock can be set back between two fetches, and an archived page can be replayed late.
    for at, kept in ((MARCH, MARCH), (FEBRUARY, MARCH), (APRIL, APRIL)):
        record_unchanged(tmp_path, _batch(), at, repair=True)
        assert last_unchanged(tmp_path, _batch()) == kept
    assert last_unchanged(tmp_path, _batch("may")) is None
    record_unchanged(tmp_path, _batch("may"), MARCH, repair=True)
    assert last_unchanged(tmp_path, _batch("may")) == MARCH
    assert last_unchanged(tmp_path, _batch()) is None


def test_each_source_has_its_own_file(tmp_path: Path) -> None:
    other = _batch(source_id="space:fixture.json")
    record_unchanged(tmp_path, _batch(), MARCH, repair=True)
    record_unchanged(tmp_path, other, APRIL, repair=True)
    assert last_unchanged(tmp_path, _batch()) == MARCH
    assert last_unchanged(tmp_path, other) == APRIL
    assert not [path for path in (tmp_path / "staging").rglob("*") if path.is_file()]


@pytest.mark.parametrize("content", ["", "{", '{"version": 2}', "[]"])
def test_only_a_fetch_replaces_an_unreadable_file(tmp_path: Path, content: str) -> None:
    path = unchanged_path(tmp_path, SOURCE)
    path.parent.mkdir(parents=True)
    path.write_text(content, encoding="ascii")
    with pytest.raises(ArchiveError):
        last_unchanged(tmp_path, _batch())
    with pytest.raises(ArchiveError):
        record_unchanged(tmp_path, _batch(), FEBRUARY, repair=False)
    assert path.read_text(encoding="ascii") == content
    record_unchanged(tmp_path, _batch(), MARCH, repair=True)
    assert last_unchanged(tmp_path, _batch()) == MARCH


def test_a_link_is_not_followed(tmp_path: Path) -> None:
    path, target = unchanged_path(tmp_path, SOURCE), tmp_path / "elsewhere"
    path.parent.mkdir(parents=True)
    target.write_text("kept", encoding="ascii")
    path.symlink_to(target)
    with pytest.raises(ArchiveError):
        last_unchanged(tmp_path, _batch())
    record_unchanged(tmp_path, _batch(), MARCH, repair=True)
    assert target.read_text(encoding="ascii") == "kept"
