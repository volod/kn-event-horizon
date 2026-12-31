"""The file that names the runs which archived a source before its first load."""

from pathlib import Path

import pytest

from kn.archive.model import ArchiveError
from kn.engine.first_runs import _write, first_runs, first_runs_path

SOURCE = "space:snapshot"


def test_names_are_kept_for_each_source_in_private_files(tmp_path: Path) -> None:
    assert first_runs(tmp_path, SOURCE) == frozenset()
    path = first_runs_path(tmp_path, SOURCE)
    _write(tmp_path, SOURCE, frozenset({"one"}))
    # What an interrupted write left does not stop the next one.
    path.with_suffix(".partial").write_text("{", encoding="ascii")
    _write(tmp_path, SOURCE, frozenset({"one", "two"}))
    assert first_runs(tmp_path, SOURCE) == {"one", "two"}
    assert first_runs(tmp_path, "space:other") == frozenset()
    assert [item.name for item in path.parent.iterdir()] == [path.name]
    modes = [item.stat().st_mode & 0o777 for item in (path, path.parent, path.parent.parent)]
    assert modes == [0o600, 0o700, 0o700]


@pytest.mark.parametrize("content", ["", "{", '{"version": 2, "runs": []}', "[]"])
def test_an_unreadable_file_is_refused(tmp_path: Path, content: str) -> None:
    path = first_runs_path(tmp_path, SOURCE)
    path.parent.mkdir(parents=True)
    path.write_text(content, encoding="ascii")
    with pytest.raises(ArchiveError):
        first_runs(tmp_path, SOURCE)


def test_a_link_is_not_followed(tmp_path: Path) -> None:
    path, target = first_runs_path(tmp_path, SOURCE), tmp_path / "elsewhere"
    path.parent.mkdir(parents=True)
    target.write_text('{"version": 1, "runs": []}', encoding="ascii")
    path.symlink_to(target)
    with pytest.raises(ArchiveError):
        first_runs(tmp_path, SOURCE)
