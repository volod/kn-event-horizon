"""Batches replay in the order of their loads."""

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import cast

import pytest

from kn.archive.model import BatchKey, Metadata
from kn.engine.replay_order import as_loaded


def _capture(
    name: str, day: int, run: str, source: str = "pages", content: str | None = None
) -> Metadata:
    fields = SimpleNamespace(
        record_id=name,
        key="response",
        payload_sha256=content or name,
        config_sha256="profile",
        code_sha256="code",
        mime_type="application/json",
        fetched_at=datetime(2026, 1, day, tzinfo=UTC),
        batch=BatchKey(
            domain="fixture",
            source_id=f"fixture:{source}",
            run_id=run,
            batch_id="snapshot",
        ),
    )
    return cast(Metadata, fields)


def _order(captures: list[Metadata], recorded: dict[str, int]) -> list[str]:
    return [item.record_id for item in as_loaded(captures, recorded)]


def test_batches_of_different_sources_replay_in_the_order_of_their_loads() -> None:
    captures = [
        _capture("copy", 1, "curated", "curated"),
        _capture("early", 2, "e", "early"),
        _capture("unnamed", 3, "u", "unnamed"),
        _capture("page-1", 4, "first"),
        _capture("page-2", 4, "first"),
        _capture("loaded-late", 5, "archived", "other"),
        _capture("late", 6, "l", "late"),
        _capture("page-3", 7, "second"),
        _capture("recipe", 8, "curated", "curated"),
    ]
    recorded = {
        "page-2": 1,
        "late": 5,
        "early": 9,
        "page-3": 12,
        "recipe": 14,
        "loaded-late": 20,
    }
    assert _order(captures, recorded) == [
        "unnamed",
        "page-1",
        "page-2",
        "late",
        "early",
        "page-3",
        "copy",
        "recipe",
        "loaded-late",
    ]


def test_batches_of_one_source_replay_in_the_order_of_their_loads() -> None:
    """Also when the clock was set back. The journal does not name a batch that stated nothing."""
    captures = [
        _capture("empty-start", 1, "a"),
        _capture("clock-set-back", 2, "b"),
        _capture("empty-after-it", 3, "c"),
        _capture("first", 4, "d"),
        _capture("empty", 5, "e"),
        _capture("other", 6, "o", "other"),
        _capture("tied-second", 7, "f"),
        _capture("tied-first", 7, "g"),
        _capture("empty-end", 8, "h"),
    ]
    recorded = {"first": 3, "other": 4, "tied-first": 6, "tied-second": 7, "clock-set-back": 9}
    assert _order(captures, recorded) == [
        "empty-start",
        "first",
        "empty",
        "other",
        "tied-first",
        "tied-second",
        "empty-end",
        "clock-set-back",
        "empty-after-it",
    ]


@pytest.mark.parametrize("day", [1, 3, 5])
def test_an_unchanged_page_follows_the_batch_with_its_content(day: int) -> None:
    """Whatever its capture time says. Elsewhere it would be loaded a second time."""
    captures = [
        _capture("first", 4, "a", content="page"),
        _capture("second", 2, "b"),
        _capture("unchanged", day, "c", content="page"),
        _capture("last", 6, "d"),
    ]
    recorded = {"first": 1, "second": 2, "last": 3}
    assert _order(captures, recorded) == ["first", "unchanged", "second", "last"]


def test_tied_batches_that_the_journal_does_not_name_are_reported(
    caplog: pytest.LogCaptureFixture,
) -> None:
    days = {"a": 1, "b": 1, "c": 2}
    tied = [_capture(name, day, name) for name, day in days.items()]
    assert _order(tied, {}) == ["a", "b", "c"]
    (message,) = [item.getMessage() for item in caplog.records]
    assert message.startswith("2 runs of fixture:pages captured at 2026-01-01T00:00:00+00:00")
    caplog.clear()
    assert _order(tied, {"b": 1}) == ["b", "a", "c"]
    assert not caplog.records


def test_the_batches_of_one_run_are_not_reported_as_tied(caplog: pytest.LogCaptureFixture) -> None:
    """An instance import and its last part have the same time. An unchanged one is unnamed."""
    manifest = _capture("manifest", 1, "run")
    part = _capture("part", 1, "run")
    part.batch = part.batch.model_copy(update={"batch_id": "part-1"})
    assert _order([part, manifest], {}) == ["part", "manifest"]
    assert not caplog.records


def test_no_batch_follows_one_that_only_repeats_a_withdrawn_one() -> None:
    """A sweep used `repeat` after `second` was loaded, although it was captured before."""

    def of_run(name: str, day: int, run: str, batch_id: str) -> Metadata:
        item = _capture(name, day, run)
        return cast(
            Metadata,
            SimpleNamespace(
                **{**vars(item), "batch": item.batch.model_copy(update={"batch_id": batch_id})}
            ),
        )

    captures = [
        of_run("first", 1, "1", "page"),
        of_run("repeat", 2, "2", "page"),
        of_run("repeat-manifest", 2, "2", "z-manifest"),
        # The journal does not name this batch, because it stated nothing. It was loaded.
        of_run("empty", 3, "3", "page"),
        of_run("second", 4, "4", "page"),
    ]
    recorded = {"first": 1, "second": 5, "repeat": 9}
    ordered = as_loaded(captures, recorded, {"repeat"})
    assert [item.record_id for item in ordered] == [
        "first",
        "empty",
        "second",
        "repeat",
        "repeat-manifest",
    ]
