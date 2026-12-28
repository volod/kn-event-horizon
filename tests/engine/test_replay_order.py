"""Batches replay in the order of their loads, and packages again while a record waits for another one."""

from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from kn.archive import Archive
from kn.archive.model import ArchiveError, BatchKey, Metadata
from kn.engine import replay
from kn.engine.replay_order import as_loaded
from kn.interchange import importer


def _capture(name: str, day: int, run: str | None = None, source: str = "pages") -> Metadata:
    """A page of a run, or a package when no run is given."""
    fields = SimpleNamespace(
        record_id=name,
        mime_type="application/zip",
        fetched_at=datetime(2026, 1, day, tzinfo=UTC),
        batch=BatchKey(
            domain="fixture",
            source_id=f"fixture:{'package' if run is None else source}",
            run_id=run or name,
            batch_id="interchange" if run is None else "snapshot",
        ),
    )
    return cast(Metadata, fields)


def _order(captures: list[Metadata], recorded: dict[str, int]) -> list[str]:
    return [item.record_id for item in as_loaded(captures, recorded)]


def test_batches_of_different_sources_replay_in_the_order_of_their_loads() -> None:
    captures = [
        _capture("copy", 1, "curated", "curated"),
        _capture("early-package", 2),
        _capture("unnamed-package", 3),
        _capture("page-1", 4, "first"),
        _capture("page-2", 4, "first"),
        _capture("loaded-late", 5, "archived", "other"),
        _capture("late-package", 6),
        _capture("page-3", 7, "second"),
        _capture("recipe", 8, "curated", "curated"),
    ]
    recorded = {
        "page-2": 1,
        "late-package": 5,
        "early-package": 9,
        "page-3": 12,
        "recipe": 14,
        "loaded-late": 20,
    }
    assert _order(captures, recorded) == [
        "page-1",
        "page-2",
        "late-package",
        "early-package",
        "page-3",
        "copy",
        "recipe",
        "loaded-late",
        "unnamed-package",
    ]


def test_batches_of_one_source_keep_their_capture_order() -> None:
    captures = [
        _capture("empty-start", 1, "a"),
        _capture("clock-set-back", 2, "b"),
        _capture("first", 3, "c"),
        _capture("unchanged", 4, "d"),
        _capture("package", 5),
        _capture("tied-second", 6, "e"),
        _capture("tied-first", 6, "f"),
        _capture("unchanged-end", 7, "g"),
    ]
    recorded = {"first": 3, "package": 4, "tied-first": 6, "tied-second": 7, "clock-set-back": 9}
    assert _order(captures, recorded) == [
        "empty-start",
        "clock-set-back",
        "first",
        "unchanged",
        "package",
        "tied-first",
        "tied-second",
        "unchanged-end",
    ]


@pytest.mark.parametrize(
    ("rounds", "refused"),
    [([], False), ([(2, 1), (1, 0), (0,)], False), ([(2, 1), (2, 1)], True), ([(None,)], True)],
)
def test_waiting_packages_replay_until_a_round_restores_none(
    monkeypatch: pytest.MonkeyPatch, rounds: list[tuple[int | None, ...]], refused: bool
) -> None:
    left = iter([count for counts in rounds for count in counts])
    monkeypatch.setattr(importer, "replay_interchange", lambda *_: next(left))
    packages = [_capture("a", 1), _capture("b", 2)] if rounds else []

    def run() -> None:
        replay._replay_deferred(cast(Any, None), Path(), cast(Archive, None), packages)

    if refused:
        with pytest.raises(ArchiveError, match="replay_predecessor"):
            run()
    else:
        run()
    assert next(left, None) is None


def test_tied_batches_that_the_journal_does_not_name_are_reported(
    caplog: pytest.LogCaptureFixture,
) -> None:
    tied = [_capture("a", 1), _capture("b", 1), _capture("page", 1, "run"), _capture("c", 2)]
    assert _order(tied, {}) == ["page", "a", "b", "c"]
    (message,) = [item.getMessage() for item in caplog.records]
    assert message.startswith("2 batches of fixture:package captured at 2026-01-01T00:00:00+00:00")
    caplog.clear()
    assert _order(tied, {"b": 1}) == ["page", "b", "a", "c"]
    assert not caplog.records
