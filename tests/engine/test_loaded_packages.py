"""The file that names the packages that were loaded."""

from pathlib import Path

import pytest
from sqlalchemy.exc import IntegrityError, OperationalError

from kn.archive.model import ArchiveError, BatchKey
from kn.engine.packages.loaded import (
    loaded_path,
    loaded_runs,
    name_loaded,
    refused_commit,
    was_loaded,
)

SOURCE = "space:gauges"


def _batch(run_id: str, source_id: str = SOURCE) -> BatchKey:
    return BatchKey(domain="space", source_id=source_id, run_id=run_id, batch_id="snapshot")


def test_only_a_named_package_was_loaded_once_the_source_has_a_history(tmp_path: Path) -> None:
    assert loaded_runs(tmp_path, SOURCE) is None
    assert was_loaded(tmp_path, _batch("one"))
    name_loaded(tmp_path, SOURCE, ())
    assert loaded_runs(tmp_path, SOURCE) == frozenset()
    assert not was_loaded(tmp_path, _batch("one"))
    # A database that holds less than the file takes no name away.
    for run in ("one", "two"):
        name_loaded(tmp_path, SOURCE, {_batch(run)})
    assert loaded_runs(tmp_path, SOURCE) == {"one", "two"}
    assert loaded_runs(tmp_path, "space:gauges.json") is None
    assert not [path for path in (tmp_path / "staging").rglob("*") if path.is_file()]


@pytest.mark.parametrize(
    ("error", "before", "kept"),
    [
        (IntegrityError, {"one"}, {"one"}),
        (IntegrityError, {"one", "two"}, {"one", "two"}),
        # The connection was lost, so the commit can have succeeded.
        (OperationalError, {"one"}, {"one", "two"}),
    ],
)
def test_a_refused_commit_takes_back_only_its_own_name(
    tmp_path: Path, error: type[IntegrityError], before: set[str], kept: set[str]
) -> None:
    name_loaded(tmp_path, SOURCE, {_batch(run) for run in before})
    with pytest.raises(error), refused_commit(tmp_path, _batch("two")):
        name_loaded(tmp_path, SOURCE, {_batch("two")})
        raise error("commit", None, Exception())
    assert loaded_runs(tmp_path, SOURCE) == kept


@pytest.mark.parametrize("content", ["", "{", '{"version": 2, "runs": []}', "[]"])
def test_an_unreadable_file_is_refused_and_kept(tmp_path: Path, content: str) -> None:
    path = loaded_path(tmp_path, SOURCE)
    path.parent.mkdir(parents=True)
    path.write_text(content, encoding="ascii")
    with pytest.raises(ArchiveError):
        loaded_runs(tmp_path, SOURCE)
    with pytest.raises(ArchiveError):
        name_loaded(tmp_path, SOURCE, {_batch("one")})
    assert path.read_text(encoding="ascii") == content


def test_a_link_is_not_followed(tmp_path: Path) -> None:
    path, target = loaded_path(tmp_path, SOURCE), tmp_path / "elsewhere"
    path.parent.mkdir(parents=True)
    target.write_text('{"version": 1, "runs": []}', encoding="ascii")
    path.symlink_to(target)
    with pytest.raises(ArchiveError):
        loaded_runs(tmp_path, SOURCE)
