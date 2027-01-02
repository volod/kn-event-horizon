"""The first rebuild of an archive without a history stops, and a repeat loads the whole archive."""

import shutil
from collections.abc import Callable, Sequence
from typing import Any

import pytest

from kn.archive import Archive
from kn.cli import main
from kn.engine import loader, snapshot
from tests.engine.recapture_support import Source
from tests.engine.test_recapture import source as source
from tests.engine.test_snapshot import invoke
from tests.engine.test_unchanged_replay import APRIL, FEBRUARY, JANUARY, _fails
from tests.engine.test_unknown_claims import empty as empty

# What the source shows. The second page is unchanged, and the last one repeats the first.
SHOWN: Sequence[Sequence[int]] = ([JANUARY], [JANUARY], [FEBRUARY], [], [JANUARY])
# Where a rebuild stops: the function that raises, and the call that does.
type Stop = tuple[Any, str, int]
INSIDE_A_LOAD: Stop = (loader, "track_all", 2)
BEFORE_A_PAGE: Sequence[Stop] = [
    (snapshot, "run_snapshot", page) for page in range(1, len(SHOWN) + 1)
]


def stops(monkeypatch: pytest.MonkeyPatch, stop: Stop, rebuild: Callable[[], object]) -> None:
    """The process ends at this call of the function."""
    module, name, last = stop
    original, calls = getattr(module, name), 0

    def counted(*args: Any, **kwargs: Any) -> Any:
        nonlocal calls
        calls += 1
        if calls == last:
            raise KeyboardInterrupt
        return original(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(module, name, counted)
        with pytest.raises(KeyboardInterrupt):
            rebuild()


def _rebuild() -> None:
    assert main(["--json", "db", "rebuild"]) == 0


def _shows(source: Source) -> None:
    for masses in SHOWN:
        source.show(masses)
        source.run()


def _loses_history(source: Source) -> None:
    shutil.rmtree(source.root / "identity")


def _state(source: Source) -> Any:
    """What a rebuild gives, without the keys of the objects that it made."""
    tables = source.tables()
    claims = sorted(
        (row["field_id"], str(row["original_value"]), source.run_of(row["evidence_id"]))
        for row in tables["claims"]
    )
    facts = sorted(
        (row["field_id"], str(row["knowledge_from"]), str(row["knowledge_to"]))
        for row in tables["canonical_facts"]
    )
    return source.checkpoints(), claims, facts, len(tables["claim_confirmations"])


def _repeats_give(source: Source, expected: Any) -> None:
    for _ in range(2):
        _rebuild()
        assert _state(source) == expected


@pytest.mark.parametrize(
    "stopped",
    [*((stop,) for stop in BEFORE_A_PAGE), (INSIDE_A_LOAD,), (BEFORE_A_PAGE[3], BEFORE_A_PAGE[1])],
    ids=[*(f"before-{page}" for page in range(1, len(SHOWN) + 1)), "inside-2", "twice"],
)
def test_a_stopped_rebuild_can_be_repeated(
    source: Source, monkeypatch: pytest.MonkeyPatch, stopped: Sequence[Stop]
) -> None:
    _shows(source)
    _loses_history(source)
    _rebuild()
    expected = _state(source)
    _loses_history(source)
    for stop in stopped:
        stops(monkeypatch, stop, _rebuild)
    _repeats_give(source, expected)
    assert source.run()["status"] == "not_modified"


def test_the_source_waits_for_the_repeat(source: Source, monkeypatch: pytest.MonkeyPatch) -> None:
    _shows(source)
    _loses_history(source)
    _rebuild()
    expected = _state(source)
    _loses_history(source)
    stops(monkeypatch, BEFORE_A_PAGE[2], _rebuild)
    journal, captures = source.journal(), Archive.configured().verify()["captures"]
    source.state(APRIL)
    for replay in ((), ("--archive-run-id", source.runs[0])):
        result = invoke(source.profile, source.caplog, *replay, exit_code=1)
        assert (result["error"]["code"], result["error"]["rule"]) == (
            "E_SOURCE_CONFIG",
            "stoppedRebuild",
        )
    assert Archive.configured().verify()["captures"] == captures
    assert source.journal() == journal
    _repeats_give(source, expected)
    assert source.run()["status"] in {"success", "partial"}
    source.rebuilds_give_the_same()


def test_a_sweep_waits_for_the_repeat(source: Source, monkeypatch: pytest.MonkeyPatch) -> None:
    _shows(source)
    _loses_history(source)
    stops(monkeypatch, BEFORE_A_PAGE[2], _rebuild)
    journal = source.journal()
    command = ["--json", "raw", "enforce-retention", "--at", source.expiries[0].isoformat()]
    assert main(command) == 1
    assert "claims_not_loaded" in source.caplog.messages[-1]
    assert source.journal() == journal


def test_a_source_whose_pages_were_all_withdrawn_runs_after_the_repeat(
    source: Source, empty: Callable[[], None], monkeypatch: pytest.MonkeyPatch
) -> None:
    source.run(JANUARY)
    empty()
    _loses_history(source)
    stops(monkeypatch, BEFORE_A_PAGE[0], _rebuild)
    source.sweep(until=1)
    _rebuild()
    assert source.checkpoints() == []
    assert source.run()["checkpoint_revision"] == 1


def test_a_failed_run_stays_out_of_each_repeat(
    source: Source, monkeypatch: pytest.MonkeyPatch
) -> None:
    _shows(source)
    _loses_history(source)
    _rebuild()
    expected = _state(source)
    root, elsewhere = Archive.configured().root, source.root / "elsewhere"
    root.rename(elsewhere)
    _loses_history(source)
    _rebuild()
    elsewhere.rename(root)
    _fails(source, monkeypatch, APRIL)
    stops(monkeypatch, BEFORE_A_PAGE[2], _rebuild)
    _repeats_give(source, expected)
