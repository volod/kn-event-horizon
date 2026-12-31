"""An operator replays a page that is older than the last fetch that found the source unchanged."""

from collections.abc import Callable
from typing import Any

import pytest

from kn.archive import Archive
from kn.engine import snapshot
from kn.engine.last_unchanged import unchanged_path
from kn.engine.outcomes import RunFailure
from kn.engine.packages import runner as packages
from kn.engine.packages.files import PackageLimits
from kn.engine.packages.staging import PackageStaging
from tests.books.test_archive_load import invoke as command
from tests.engine.recapture_support import Source
from tests.engine.test_package_layout import FIXTURE, PACKAGE
from tests.engine.test_package_recapture import Datasets
from tests.engine.test_package_recapture import datasets as datasets
from tests.engine.test_prefetched_run import GAUGES
from tests.engine.test_prefetched_run import database as database
from tests.engine.test_recapture import source as source
from tests.engine.test_snapshot import invoke
from tests.sources.lifecycle_support import SOURCE

JANUARY, FEBRUARY, APRIL = 100000, 200000, 300000


def _refuse(_archive: Archive, _source_id: str) -> None:
    raise RunFailure("integrity_lost")


def _fails(source: Source, monkeypatch: pytest.MonkeyPatch, mass: int | None = None) -> str:
    """A run that archives the page and stops before it loads it."""
    if mass is not None:
        source.state(mass)
    with monkeypatch.context() as patch:
        patch.setattr(snapshot, "check_retained_source", _refuse)
        result = invoke(source.profile, source.caplog, exit_code=1)
    assert (result["status"], result["error_code"]) == ("failed", "integrity_lost")
    return str(result["run_id"])


def _replay(source: Source, run_id: str, exit_code: int = 0) -> dict[str, Any]:
    result: dict[str, Any] = invoke(
        source.profile, source.caplog, "--archive-run-id", run_id, exit_code=exit_code
    )
    return result


def _is_skipped(source: Source, run_id: str) -> None:
    before, journal = source.tables(), source.journal()
    result = _replay(source, run_id)
    assert (result["status"], result["claim_count"]) == ("skipped", 0)
    assert result["checkpoint_revision"] == 1
    assert (source.tables(), source.journal()) == (before, journal)


@pytest.mark.parametrize("rebuilt", [False, True], ids=["live", "rebuilt"])
def test_a_page_older_than_an_unchanged_one_is_not_loaded(
    source: Source, monkeypatch: pytest.MonkeyPatch, rebuilt: bool
) -> None:
    first = source.run(JANUARY)
    failed = _fails(source, monkeypatch, FEBRUARY)
    assert source.run(JANUARY)["status"] == "not_modified"
    if rebuilt:
        source.rebuilds_give_the_same()
    _is_skipped(source, failed)
    assert source.masses() == [(str(JANUARY), first["run_id"])]
    source.rebuilds_give_the_same()


def test_a_failed_page_is_loaded_when_the_source_was_not_seen_since(
    source: Source, monkeypatch: pytest.MonkeyPatch
) -> None:
    source.run(JANUARY)
    assert source.run()["status"] == "not_modified"
    failed = _fails(source, monkeypatch, FEBRUARY)
    result = _replay(source, failed)
    assert (result["status"], result["checkpoint_revision"]) == ("success", 2)
    assert source.masses() == [(str(FEBRUARY), failed)]
    source.rebuilds_give_the_same()


def test_a_replayed_page_that_says_nothing_new_counts_as_shown(
    source: Source, monkeypatch: pytest.MonkeyPatch
) -> None:
    source.run(JANUARY)
    failed = _fails(source, monkeypatch, FEBRUARY)
    unchanged = _fails(source, monkeypatch, JANUARY)
    assert _replay(source, unchanged)["status"] == "not_modified"
    _is_skipped(source, failed)


def test_an_unreadable_time_stops_a_replay_until_the_next_unchanged_fetch(
    source: Source, monkeypatch: pytest.MonkeyPatch
) -> None:
    source.run(JANUARY)
    failed = _fails(source, monkeypatch, FEBRUARY)
    source.run(JANUARY)
    unchanged_path(Archive.configured().root, SOURCE).write_text("{", encoding="ascii")
    before = source.tables()
    result = _replay(source, failed, exit_code=1)
    assert (result["status"], result["error_code"]) == ("failed", "integrity_lost")
    assert source.tables() == before
    assert source.run()["status"] == "not_modified"
    _is_skipped(source, failed)


class Packages:
    """The gauge source, whose staged files a test replaces."""

    def __init__(self, datasets: Datasets, stage: Callable[[str], None]) -> None:
        self.datasets, self.stage = datasets, stage

    def fails(self, monkeypatch: pytest.MonkeyPatch, note: str) -> str:
        self.stage(note)
        with monkeypatch.context() as patch:
            patch.setattr(packages, "check_retained_source", _refuse)
            result = self.datasets.run(code=1)
        assert (result["status"], result["error_code"]) == ("failed", "integrity_lost")
        return str(result["run_id"])

    def replay(self, run_id: str) -> dict[str, Any]:
        profile = str(self.datasets.profiles[GAUGES])
        result: dict[str, Any] = command(
            self.datasets.caplog, "source", "replay", profile, "--archive-run-id", run_id
        )
        return result

    def is_skipped(self, run_id: str, revision: int = 1) -> None:
        before = self.datasets.rows()
        result = self.replay(run_id)
        assert (result["status"], result["checkpoint_revision"]) == ("skipped", revision)
        assert self.datasets.rows() == before


@pytest.fixture
def gauges(datasets: Datasets, monkeypatch: pytest.MonkeyPatch) -> Packages:
    location = datasets.root / "gauges"
    monkeypatch.setenv("KN_FIXTURE_PACKAGE", str(location))

    def stage(note: str) -> None:
        for path in FIXTURE.rglob("*"):
            if path.is_file():
                target = location / path.relative_to(FIXTURE)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(path.read_bytes())
        (location / "readme.txt").write_text(note, encoding="ascii")
        name, limits = GAUGES.partition(":")[2], PackageLimits.from_profile(PACKAGE)
        PackageStaging(Archive.configured().root, "space", name, limits).fetch(location)

    return Packages(datasets, stage)


def _stage(gauges: Packages, note: str) -> dict[str, Any]:
    gauges.stage(note)
    return gauges.datasets.run()


def test_a_package_older_than_an_unchanged_one_is_not_loaded(
    gauges: Packages, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _stage(gauges, "January")["status"] == "success"
    failed = gauges.fails(monkeypatch, "February")
    assert _stage(gauges, "January")["status"] == "not_modified"
    gauges.is_skipped(failed)


def test_a_failed_package_is_loaded_when_the_source_was_not_seen_since(
    gauges: Packages, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stage(gauges, "January")
    assert gauges.datasets.run()["status"] == "not_modified"
    failed = gauges.fails(monkeypatch, "February")
    result = gauges.replay(failed)
    assert (result["status"], result["checkpoint_revision"]) == ("success", 2)
    gauges.datasets.rebuilds_give_the_same()
