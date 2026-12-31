"""Where kept captures no longer state a record, and when an update cursor stops looking for it."""

from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

from kn.identity.model import Seen, SourceKey, Version
from kn.identity.state import State
from kn.interchange.inventree.imports.gaps import Gap, Listing, end_at_listings, find_gaps
from kn.interchange.inventree.imports.recapture import Recapture, last_captures
from kn.interchange.inventree.imports.searches import SEARCHES_NAME, Search, keep_ended, read_ended

SOURCE = "microelectronics:gaps"
OFFER = "supplier_part:1"


def _day(day: int) -> datetime:
    return datetime(2026, 12, day, tzinfo=UTC)


def _state(*observed: tuple[int, str]) -> State:
    """A journal of one record: the day and the content of each observation, as it arrived."""
    record = SourceKey(source=SOURCE, key=OFFER)
    versions: dict[str, Version] = {}
    events = []
    for position, (day, content) in enumerate(observed, 1):
        about = {"observed_at": _day(day), "archive_record_id": f"capture-{day}"}
        payload: Version | Seen
        if content in versions:
            payload = Seen.model_construct(version_id=content, **about)
        else:
            payload = Version.model_construct(record=record, content_digest=content, **about)
            versions[content] = payload
        events.append(SimpleNamespace(payload=payload, event_id=content, sequence=position))
    return cast(State, SimpleNamespace(events=events, versions=versions))


def _gap(end: int | None = None, key: str = OFFER) -> Gap:
    return Gap(key, "a", _day(1), _day(3), None if end is None else _day(end))


def test_a_gap_is_a_content_that_no_kept_capture_states() -> None:
    state = _state((1, "a"), (3, "a"), (5, "b"))
    gone = {"capture-1", "capture-3"}
    assert find_gaps(state, SOURCE, gone) == [_gap(end=5)]
    assert find_gaps(state, SOURCE, {"capture-1"}) == []
    assert find_gaps(state, "microelectronics:other", gone) == []
    # A sweep added the observation of day 3 after that of day 5.
    late = _state((1, "a"), (5, "b"), (3, "a"))
    assert find_gaps(late, SOURCE, {"capture-1"}) == []
    assert find_gaps(late, SOURCE, gone) == [_gap(end=5)]
    record = SourceKey(source=SOURCE, key=OFFER)
    assert last_captures(late, SOURCE) == {record: "capture-5"}


def test_a_gap_spans_the_time_between_two_contents() -> None:
    assert [day for day in range(1, 8) if _gap(end=5).spans(_day(day))] == [2, 3, 4]
    assert _gap().spans(_day(31))


def test_a_complete_listing_after_the_last_observation_ends_a_gap() -> None:
    offers, parts = frozenset({"supplier_part"}), frozenset({"part"})
    listings = [
        Listing(_day(9), offers),
        Listing(_day(7), offers),
        # The import that made the last observation, and one that listed something else.
        Listing(_day(3), offers),
        Listing(_day(4), parts),
    ]
    gaps = [_gap(), _gap(end=5), _gap(key=f"{OFFER}/stock"), _gap(key=f"{OFFER}/metadata")]
    ends = [gap.end for gap in end_at_listings(gaps, listings)]
    assert ends == [_day(7), _day(5), _day(7), None]


def _search(**captures: str) -> Search:
    keys = {name.replace("__", ":").replace("_of_", "/"): item for name, item in captures.items()}
    return Search.of(Recapture(frozenset(keys), frozenset(), frozenset(), keys))


def test_a_search_ends_with_a_complete_listing_and_starts_with_a_new_capture() -> None:
    lost = _search(part__1="old", part__2="old", parameter__5="old", part__3_of_metadata="old")
    assert lost.resources({}) == {"part", "parameter"}
    # Part 2 came back, and only the parts were listed completely.
    after = {"part:1": "old", "part:2": "new", "parameter:5": "old"}
    ended = lost.end({"tag": frozenset({"x"})}, {"part", "tag"}, after)
    assert ended == {"part": {"old"}}
    assert lost.resources(ended) == {"parameter"}
    # The object came back and its new capture is gone too.
    assert _search(part__1="new").resources(ended) == {"part"}


def test_ended_searches_survive_a_run_but_not_a_damaged_file(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    assert read_ended(tmp_path, "gaps") == {}
    ended = {"part": frozenset({"b", "a"})}
    keep_ended(tmp_path, "gaps", ended)
    assert read_ended(tmp_path, "gaps") == ended
    path = next(tmp_path.rglob(SEARCHES_NAME))
    for damaged in ("{", "[1]", '{"part": 1}'):
        caplog.clear()
        path.write_text(damaged, encoding="ascii")
        assert read_ended(tmp_path, "gaps") == {}
        assert "start again" in caplog.text
