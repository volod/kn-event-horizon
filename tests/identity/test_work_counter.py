"""History access, measurement isolation and failure diagnostics."""

import sys
from collections import Counter
from copy import copy, deepcopy
from operator import attrgetter, eq
from pathlib import Path
from threading import Thread
from typing import Any

import pytest
from pydantic import TypeAdapter
from pydantic_core import PydanticSerializationError

from kn.identity.events import Event
from kn.identity.state import State
from tests.identity import work_counter
from tests.identity.test_replay_scale import _history
from tests.identity.work_counter import WATCHED_LENGTH, Work
from tests.identity.write_cost import Cost, growth, report

SIZE = 2 * WATCHED_LENGTH


def _state(work: Work) -> Any:
    state: Any = State()
    state.events = list(range(SIZE))
    state.versions = {str(number): number for number in range(SIZE)}
    state.attributes.by_field["name"] = dict(state.versions)
    assert work.watch(state) is state
    return state


def test_bulk_reads_visit_the_history() -> None:
    work = Work()
    s = _state(work)
    for read in (
        lambda: s.events[:],
        lambda: [*s.events],
        lambda: s.events.copy(),
        lambda: copy(s.events),
        lambda: deepcopy(s.events),
        lambda: [].extend(s.events),
        lambda: tuple(s.events),
        lambda: tuple(reversed(s.events)),
        lambda: sorted(s.events),
        lambda: s.events + s.events[:0],
        lambda: s.events[:0] + s.events,
        lambda: s.events * 1,
        lambda: 1 * s.events,
        lambda: s.events == list(range(SIZE)),
        lambda: s.events != list(range(SIZE)),
        lambda: s.events.index(SIZE - 1),
        lambda: s.events.count(0),
        lambda: -1 in s.events,
        lambda: list(s.versions),
        lambda: list(reversed(s.versions)),
        lambda: list(reversed(s.versions.items())),
        lambda: list(reversed(s.versions.values())),
        lambda: list(reversed(s.versions.keys())),
        lambda: repr(s.versions),
        lambda: repr(s.events),
        lambda: max(s.versions.values()),
        lambda: set(s.versions.keys()),
        lambda: dict(s.versions.items()),
        lambda: dict(s.versions),
        lambda: {**s.versions},
        lambda: s.versions.copy(),
        lambda: copy(s.versions),
        lambda: deepcopy(s.versions),
        lambda: s.versions | {},
        lambda: s.versions == {str(i): i for i in range(SIZE)},
        lambda: {} | s.versions,
        lambda: s.versions.__ior__(s.versions),
        lambda: sorted(s.attributes.by_field["name"]),
    ):
        with work.counted():
            read()
        assert work.elements >= SIZE, read.__code__.co_firstlineno


def test_native_consumers_cannot_silently_bypass_the_history() -> None:
    work = Work()
    events = list(_history(WATCHED_LENGTH))
    adapter = TypeAdapter(list[Event])
    include = {"__all__": {"event_id"}}
    assert adapter.dump_json(events, include=include).count(b"event_id") == len(events)
    watched = work.watch(events, "events")
    with work.counted():
        watched.sort(key=attrgetter("sequence"))
    assert work.elements >= len(events)
    with pytest.raises(PydanticSerializationError, match="CountedList"):
        adapter.dump_json(watched, include=include)


def test_shortcuts_preserve_bounded_work() -> None:
    work = Work()
    s = _state(work)
    with work.counted():
        assert s.events != [] and not eq(s.events, [])
        assert s.versions != {} and not eq(s.versions, {})
        s.events.append(SIZE)
        s.versions["new"] = SIZE
    assert work.elements == 0
    # On CPython 3.12 equality visits entries even when two names alias the same container.
    with work.counted():
        events, versions = s.events, s.versions
        assert s.events == events and s.versions == versions
    assert work.elements_read["events"] >= len(events)
    assert work.elements_read["versions"] >= len(versions)
    with work.counted():
        assert s.events.index(0) == 0
        assert s.events[-1] == SIZE
        assert s.events != [-1] * len(s.events)
        assert next(iter(s.versions)) == "0"
        assert s.versions.get("1") == s.versions["1"]
    assert 1 <= work.elements <= 6
    with work.counted():
        assert s.events[-3:] == [SIZE - 2, SIZE - 1, SIZE]
    assert work.elements == 3


def test_moved_entries_are_counted() -> None:
    work = Work()
    s = _state(work)
    for change, moved in (
        (lambda: s.events.insert(0, -1), SIZE),
        (lambda: s.events.__delitem__(0), SIZE),
        (lambda: s.events.__setitem__(slice(0, 0), [-1]), SIZE + 1),
        (lambda: s.events.__delitem__(slice(0, 1)), SIZE),
        (lambda: s.events.insert(-1, -1), 1),
        (lambda: s.events.__delitem__(-2), 1),
        (lambda: s.events.append(SIZE), 0),
        (lambda: s.events.__delitem__(-1), 0),
        (lambda: s.events.__setitem__(0, 0), 0),
    ):
        with work.counted():
            change()
        assert work.elements == moved, change.__code__.co_firstlineno
    assert s.events == list(range(SIZE))
    with pytest.raises(IndexError):
        del s.events[SIZE]


def test_a_whole_state_is_observed_from_creation() -> None:
    work = Work(whole=True)
    state: Any = work.watch(State())
    names = state.attributes.by_field
    for number in range(SIZE):
        state.events.append(number)
        # The first write goes to the default that setdefault returns, before it is wrapped.
        names.setdefault("name", {})[number] = number
        state.record_links.setdefault("record", []).append(number)
    for read, source in (
        (lambda: tuple(state.events), "events"),
        (lambda: dict(names["name"]), "attributes.by_field[]"),
        (lambda: list(state.record_links["record"]), "record_links[]"),
    ):
        with work.counted():
            assert len(read()) == SIZE
        assert work.elements_read == {source: SIZE}


def test_the_counts_name_their_source() -> None:
    work = Work()
    state = _state(work)
    with work.counted():
        state.identifiers("lei", "1")
        assert len(state.events[:]) == len(sorted(state.attributes.by_field["name"])) == SIZE
    assert work.elements_read == {"events": SIZE, "attributes.by_field.name": SIZE}
    assert set(work.steps_run) == {"identity/state.py State.identifiers"}
    assert work.steps == work.steps_run.total() > 0


def test_unrelated_thread_does_not_contribute() -> None:
    work = Work()
    thread = Thread(target=State().identifiers, args=("lei", "1"))
    with work.counted():
        thread.start()
        thread.join()
    assert not work.steps_run


def test_other_monitor_survives_an_interrupted_measurement() -> None:
    monitor = sys.monitoring
    occupied = 4
    reserve = monitor.get_tool(occupied) is None
    if reserve:
        monitor.use_tool_id(occupied, "other")
    try:
        before = [monitor.get_tool(i) for i in range(6)]
        with pytest.raises(RuntimeError, match="interrupted"), Work().counted():
            raise RuntimeError("interrupted")
        assert before == [monitor.get_tool(i) for i in range(6)]
    finally:
        if reserve:
            monitor.free_tool_id(occupied)


def test_file_reads_count_their_bytes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "journal"
    path.write_bytes(b"x" * SIZE)
    work = Work()
    if Path(work_counter.THREAD_IO).is_file():
        for expected in (0, SIZE, 0):
            with work.counted(files=True):
                if expected:
                    path.read_bytes()
            assert work.file_bytes == expected
    monkeypatch.setattr(work_counter, "THREAD_IO", str(tmp_path / "missing"))
    with pytest.raises(RuntimeError, match="Linux"), work.counted(files=True):
        pytest.fail("missing measurement")
    with work.counted():
        pass


def test_report_uses_the_violating_pair_and_keeps_the_sql() -> None:
    def cost(blocks: int, rows: int, name: str) -> Cost:
        return Cost(
            1,
            1,
            rows,
            blocks,
            1,
            0,
            0,
            {
                "blocks": Counter({name: blocks}),
                "rows": Counter({name: rows}),
                "statements": Counter({"SELECT count(state) FROM identity.objects": 1}),
            },
        )

    small = [cost(205, 2026, "a"), cost(100, 2030, "b")]
    assert not growth(small, [cost(200, 22, "c")])
    large = [cost(209, 2040, "c")]
    message = report(small, large)
    assert "100 -> 209" in message and "small size, submit 2" in message
    assert "SELECT count(state)" in message and "  c: 0 -> 209" in message
    assert "no growth" in report(small, [cost(200, 22, "c")]).lower()
