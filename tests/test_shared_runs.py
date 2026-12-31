"""Runs that share the computer divide it, all finish, and fail together."""

from pathlib import Path

import pytest

from tests import shared_runs
from tests.worker_sizing import (
    GIB,
    HEAVY,
    INTEGRATION,
    Resources,
    can_share,
    share_from,
    shared,
    size_workers,
)

LARGE = Resources(16, 24 * GIB, None, 95, 100_000, 32 * GIB)


def test_two_runs_together_use_no_more_than_one_run_may() -> None:
    whole = LARGE.memory_available
    assert whole is not None
    loads = ((75, HEAVY), (25, INTEGRATION))
    parts = [size_workers(shared(LARGE, percent), load).workers for percent, load in loads]
    budgets = [HEAVY.worker_bytes, INTEGRATION.worker_bytes]
    assert sum(count * size for count, size in zip(parts, budgets, strict=True)) < whole
    assert sum(parts) <= LARGE.cpus


@pytest.mark.parametrize(
    ("available", "total", "expected"),
    [
        (24 * GIB, 32 * GIB, True),
        (10 * GIB, 32 * GIB, True),
        (10 * GIB - 1, 32 * GIB, False),
        (15 * GIB, 16 * GIB, False),
        (None, 32 * GIB, False),
    ],
)
def test_runs_share_only_a_computer_with_room_for_each(
    available: int | None, total: int, expected: bool
) -> None:
    assert can_share(Resources(16, available, None, 95, 100_000, total), [50, 50]) is expected


def test_the_smallest_share_decides() -> None:
    assert can_share(LARGE, [75, 25])
    assert not can_share(LARGE, [90, 10])


def test_a_malformed_share_stops_the_run_instead_of_taking_the_whole_computer() -> None:
    assert [share_from({"PYTEST_SHARE": value}) for value in ("", "1", "75")] == [100, 1, 75]
    for value in ("x", "0", "101", "-5"):
        with pytest.raises(ValueError, match="percentage from 1 to 100"):
            share_from({"PYTEST_SHARE": value})


def _makefile(directory: Path) -> None:
    directory.joinpath("Makefile").write_text(
        "bad:\n\t@echo share $$PYTEST_SHARE; touch bad.done; exit 3\n"
        "good:\n\t@until test -e bad.done; do sleep 0.05; done; echo share $$PYTEST_SHARE\n",
        encoding="ascii",
    )


def test_targets_run_together_and_one_failure_fails_after_all_finish(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    _makefile(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(shared_runs, "host_resources", lambda: LARGE)
    # A share given as an argument of the outer make reaches each make below it.
    monkeypatch.setenv("MAKEFLAGS", " -- PYTEST_SHARE=25")
    # `good` waits for `bad`, so it ends only when both run at the same time.
    assert shared_runs.main(["good=60", "bad=40", "--data-dir", str(tmp_path)]) == 2
    output = capfd.readouterr().out
    assert output.index("== good: exit 0") < output.index("== bad: exit 2")
    assert "share 60" in output and "share 40" in output


def test_without_room_the_targets_run_in_turn_and_stop_at_a_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    _makefile(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("PYTEST_SHARE", raising=False)
    monkeypatch.setattr(shared_runs, "host_resources", lambda: Resources(4, 9 * GIB, None))
    assert shared_runs.main(["bad=50", "good=50", "--data-dir", str(tmp_path)]) == 2
    output = capfd.readouterr().out
    assert "one after another" in output and output.count("share") == 1
