"""A rebuild after the first load of a source failed gives the live database, which holds nothing of it."""

import shutil
from pathlib import Path

import pytest

from kn.archive import Archive
from kn.cli import main
from kn.engine import snapshot
from kn.engine.first_runs import first_runs, first_runs_path
from tests.engine.conftest import Site
from tests.engine.recapture_support import Source
from tests.engine.test_mapped_run import body
from tests.engine.test_recapture import source as source
from tests.engine.test_snapshot import invoke
from tests.engine.test_unchanged_replay import FEBRUARY, JANUARY, _fails, _replay
from tests.sources.lifecycle_support import SOURCE


def _rebuild(source: Source, exit_code: int = 0) -> str:
    assert main(["--json", "db", "rebuild"]) == exit_code
    return str(source.caplog.messages[-1])


def _loses_history(source: Source) -> None:
    shutil.rmtree(source.root / "identity")


def test_a_first_page_that_failed_stays_out_until_its_replay(
    source: Source, monkeypatch: pytest.MonkeyPatch
) -> None:
    failed = _fails(source, monkeypatch, JANUARY)
    for _ in range(2):
        _rebuild(source)
        assert source.tables()["claims"] == []
    assert _replay(source, failed)["status"] == "success"
    assert source.masses() == [(str(JANUARY), failed)]
    source.rebuilds_give_the_same()


@pytest.mark.parametrize("source", ["http"], indirect=True)
def test_a_page_that_failed_after_an_empty_listing_stays_out(
    source: Source, site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    site.body = body([])
    assert source.run()["checkpoint_revision"] == 1
    _fails(source, monkeypatch, JANUARY)
    for _ in range(2):
        _rebuild(source)
        assert source.tables()["claims"] == []


def test_a_first_load_that_stopped_is_completed(
    source: Source, monkeypatch: pytest.MonkeyPatch
) -> None:
    def stop(_archive: Archive, _source_id: str) -> None:
        raise KeyboardInterrupt

    source.state(JANUARY)
    with monkeypatch.context() as patch:
        patch.setattr(snapshot, "check_retained_source", stop)
        with pytest.raises(KeyboardInterrupt):
            invoke(source.profile, source.caplog)
    resumed = source.run()
    assert (resumed["status"], resumed["attempt"]) == ("success", 2)
    source.rebuilds_give_the_same()


def test_an_archive_without_a_history_is_loaded_as_a_whole(
    source: Source, monkeypatch: pytest.MonkeyPatch
) -> None:
    source.run(JANUARY)
    failed = _fails(source, monkeypatch, FEBRUARY)
    _loses_history(source)
    _rebuild(source)
    assert source.masses() == [(str(FEBRUARY), failed)]


def test_a_failed_run_keeps_no_batch_out_that_came_without_a_history(
    source: Source, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    first = source.run(JANUARY)
    root, elsewhere = Archive.configured().root, tmp_path / "elsewhere"
    root.rename(elsewhere)
    _loses_history(source)
    _rebuild(source)
    elsewhere.rename(root)
    _fails(source, monkeypatch, FEBRUARY)
    for _ in range(2):
        _rebuild(source)
        assert source.masses() == [(str(JANUARY), first["run_id"])]


def test_only_a_source_without_a_load_is_named(
    source: Source, monkeypatch: pytest.MonkeyPatch
) -> None:
    failed = _fails(source, monkeypatch, JANUARY)
    loaded = source.run(FEBRUARY)
    _fails(source, monkeypatch, JANUARY)
    assert set(first_runs(source.root, SOURCE).runs) == {failed, loaded["run_id"]}


def test_unreadable_names_stop_a_first_run_and_a_rebuild(
    source: Source, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fails(source, monkeypatch, JANUARY)
    path = first_runs_path(source.root, SOURCE)
    path.write_text("{", encoding="ascii")
    captures = Archive.configured().verify()["captures"]
    result = invoke(source.profile, source.caplog, exit_code=1)
    assert (result["error"]["code"], result["error"]["reason"]) == ("E_RAW_ARCHIVE", "first_runs")
    assert Archive.configured().verify()["captures"] == captures
    assert '"first_runs"' in _rebuild(source, exit_code=1)
    path.unlink()
    assert source.run()["status"] == "success"
    source.rebuilds_give_the_same()
