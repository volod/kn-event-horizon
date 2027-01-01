"""A page without a valid record states nothing in the identity journal, also when it was loaded."""

import shutil
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta, tzinfo

import pytest

from kn.cli import main
from kn.engine import captures, snapshot
from kn.engine.curated import archive as curated
from kn.engine.first_runs import first_runs_path
from kn.engine.outcomes import RunFailure
from tests.engine.recapture_support import Source
from tests.engine.test_recapture import source as source
from tests.engine.test_snapshot import invoke
from tests.engine.test_unchanged_replay import FEBRUARY, JANUARY, _fails, _replay
from tests.sources.lifecycle_support import SOURCE

EMPTY: Sequence[int | str] = ()
QUARANTINED: Sequence[int | str] = ("unknown",)
silent_pages = pytest.mark.parametrize(
    "page", [EMPTY, QUARANTINED], ids=["empty-listing", "all-quarantined"]
)


def _rebuilds_give_the_live_state(source: Source) -> None:
    live = source.checkpoints()
    if source.tables()["claims"]:
        source.rebuilds_give_the_same()
        assert source.checkpoints() == live
        return
    for _ in range(2):
        assert main(["--json", "db", "rebuild"]) == 0
        assert (source.checkpoints(), source.tables()["claims"]) == (live, [])


@silent_pages
def test_a_silent_page_that_failed_after_a_load_stays_out(
    source: Source, monkeypatch: pytest.MonkeyPatch, page: Sequence[int | str]
) -> None:
    source.run(JANUARY)
    source.show(page)
    _fails(source, monkeypatch)
    _rebuilds_give_the_live_state(source)
    assert source.run(JANUARY)["status"] == "not_modified"
    assert [revision for revision, _ in source.checkpoints()] == [1]


@silent_pages
def test_a_silent_page_that_failed_before_the_first_load_stays_out_until_its_replay(
    source: Source, monkeypatch: pytest.MonkeyPatch, page: Sequence[int | str]
) -> None:
    source.show(page)
    failed = _fails(source, monkeypatch)
    _rebuilds_give_the_live_state(source)
    assert source.checkpoints() == []
    assert _replay(source, failed)["checkpoint_revision"] == 1
    _rebuilds_give_the_live_state(source)
    assert source.run()["status"] == "not_modified"


@silent_pages
def test_a_loaded_silent_page_keeps_its_checkpoint(
    source: Source, monkeypatch: pytest.MonkeyPatch, page: Sequence[int | str]
) -> None:
    source.show(page)
    assert source.run()["checkpoint_revision"] == 1
    _fails(source, monkeypatch, FEBRUARY)
    _rebuilds_give_the_live_state(source)
    source.run(JANUARY)
    source.show(page)
    assert source.run()["checkpoint_revision"] == 3
    _rebuilds_give_the_live_state(source)
    assert source.run()["status"] == "not_modified"


@pytest.mark.parametrize(
    "pages", [[EMPTY], [EMPTY, QUARANTINED, EMPTY]], ids=["one", "without-a-journal-event-between"]
)
def test_silent_pages_keep_the_order_of_their_loads_when_the_clock_is_set_back(
    source: Source, monkeypatch: pytest.MonkeyPatch, pages: Sequence[Sequence[int | str]]
) -> None:
    """Each page is fetched with a clock that stands a month before that of the page before it."""
    clock = datetime(2026, 6, 1, tzinfo=UTC)

    class Stopped(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> datetime:
            return clock

    for module in (captures, curated):
        monkeypatch.setattr(module, "datetime", Stopped)
    source.run(JANUARY)
    for page in pages:
        clock -= timedelta(days=30)
        source.show(page)
        source.run()
    assert [revision for revision, _ in source.checkpoints()] == [*range(1, len(pages) + 2)]
    _rebuilds_give_the_live_state(source)
    assert source.run()["status"] == "not_modified"


def test_an_archive_without_a_history_keeps_its_silent_pages(source: Source) -> None:
    source.run(JANUARY)
    source.show(EMPTY)
    source.run()
    live = source.checkpoints()
    shutil.rmtree(source.root / "identity")
    # The first rebuild gives the source a history, which the second one follows.
    for _ in range(2):
        assert main(["--json", "db", "rebuild"]) == 0
        assert source.checkpoints() == live


def test_a_silent_load_that_stopped_before_its_commit_is_completed(
    source: Source, monkeypatch: pytest.MonkeyPatch
) -> None:
    source.run(JANUARY)
    source.show(EMPTY)
    name = snapshot.name_silent_load

    def stop(*args: object) -> None:
        name(*args)  # type: ignore[arg-type]
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(snapshot, "name_silent_load", stop)
        with pytest.raises(KeyboardInterrupt):
            invoke(source.profile, source.caplog)
    resumed = source.run()
    assert (resumed["attempt"], resumed["checkpoint_revision"]) == (2, 2)
    _rebuilds_give_the_live_state(source)


def test_a_silent_load_that_cannot_be_named_fails(source: Source) -> None:
    source.run(JANUARY)
    path = first_runs_path(source.root, SOURCE)
    kept = path.read_bytes()
    path.write_text("{", encoding="ascii")
    source.show(EMPTY)
    result = invoke(source.profile, source.caplog, exit_code=1)
    assert (result["status"], result["error_code"]) == ("failed", RunFailure("integrity_lost").code)
    assert [revision for revision, _ in source.checkpoints()] == [1]
    assert main(["--json", "db", "rebuild"]) == 1
    path.write_bytes(kept)
    _rebuilds_give_the_live_state(source)
