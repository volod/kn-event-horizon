"""Replay validation and SQL row projection grow linearly with identity history.

The checks count work, because CPU speed and core placement change times without a defect.
"""

import logging
import re
from collections import Counter
from collections.abc import Callable
from datetime import timedelta
from inspect import getsource
from typing import Any

import pytest

from kn.identity import projection, state
from kn.identity.events import Event, event
from kn.identity.model import (
    Attribute,
    ChangeSet,
    FieldChange,
    FieldHash,
    Identifier,
    Link,
    Match,
    MatchTrace,
    Mint,
    Payload,
    SourceKey,
    Version,
)
from tests.identity.fixtures import DIGEST, NOW, fixture_lei
from tests.identity.work_counter import CountedList, Work, unobserved
from tests.sample_keys import archive_id

_LOG = logging.getLogger(__name__)

SMALL_RECORDS = 400
GROWTH = 4
# Linear work gives a ratio near GROWTH; one linear scan per event gives about GROWTH squared.
MAX_RATIO = 2 * GROWTH
PLANTED_RECORDS = 25
REPORTED_SOURCES = 5
# Collections of the state that a whole projection reads completely.
PROJECTED = ("events", "objects", "records", "holdings")
# The projection builds these rows once, as a new list.
REBUILT = "redirects"

# Work by phase and kind, for example "replay steps", with its sources.
type Costs = dict[str, Counter[str]]


def _kn_id(number: int) -> str:
    return f"kn:019b76da-a800-7000-8000-{number:012d}"


def _payloads(number: int) -> list[Payload]:
    record = SourceKey(source="fixture:scale", key=f"{number:06d}")
    kn_id = _kn_id(number)
    version = Version(
        record=record,
        version="1",
        content_digest=DIGEST,
        field_hashes=(FieldHash(field_id="organization.name", digest=DIGEST),),
        observed_at=NOW + timedelta(seconds=number),
        fetch_id=archive_id("fetch:scale"),
        archive_record_id=archive_id(f"archive:{number}"),
        code_digest=DIGEST,
    )
    return [
        version,
        Match(
            record=record,
            profile_digest=DIGEST,
            profile_version="1.0.0",
            candidates=(),
            decision="mint",
            trace=MatchTrace(
                request_digest=f"{number:064x}",
                source_version="1",
                route="no_match",
                prior=0.5,
                minted_id=kn_id,
                followup_count=4,
            ),
        ),
        Mint(kn_id=kn_id, entity_class="core.organization", anchor=record),
        Link(record=record, kn_id=kn_id, method="minted"),
        Identifier(
            kn_id=kn_id,
            namespace="lei",
            value=fixture_lei(number),
            issuer="fixture:lei",
            authority="authoritative",
            valid_from=NOW,
        ),
        Attribute(
            kn_id=kn_id,
            field_id="organization.name",
            original=f"Fixture {number}",
            normalized=f"fixture {number}",
            normalizer="legal-name-v1",
            profile_digest=DIGEST,
            record=record,
        ),
    ]


def _history(records: int) -> tuple[Event, ...]:
    events: list[Event] = []
    for number in range(1, records + 1):
        payloads = _payloads(number)
        for payload in payloads:
            events.append(_next(events[-1] if events else None, payload))
        version_id = events[-6].event_id
        changes = (FieldChange(field_id="organization.name", change="added", current_hash=DIGEST),)
        events.append(_next(events[-1], ChangeSet(version_id=version_id, changes=changes)))
    return tuple(events)


def _next(previous: Event | None, payload: Payload) -> Event:
    return event(
        payload,
        previous=previous,
        occurred_at=NOW,
        actor="engine:fixture",
        reason="Scale fixture",
        evidence="archive:fixture",
    )


def _costs(events: tuple[Event, ...], monkeypatch: pytest.MonkeyPatch) -> Costs:
    """Count replay and projection separately, on collections observed from their creation."""
    expected = projection.rows(state.replay(events))
    work = Work(whole=True)
    new_state, project_events = state.State, projection._events

    def observed_events(source: Any, result: projection.Rows) -> None:
        for name, found in result.items():
            result[name] = work.watch(found, f"rows.{name}")
        project_events(source, result)

    with monkeypatch.context() as patched:
        patched.setattr(state, "State", lambda: work.watch(new_state()))
        patched.setattr(projection, "_events", observed_events)
        history: Any = CountedList(list(events), work, "input")
        with work.counted():
            replayed = state.replay(history)
        costs = _phase("replay", work)
        _observed("state after replay", unobserved(replayed))
        with work.counted():
            result = projection.rows(replayed)
        costs |= _phase("projection", work)
        _observed("state after projection", unobserved(replayed))
        plain = [name for name, found in result.items() if type(found) is list]
        _observed("rows after projection", sorted(set(plain) - {REBUILT}))
    # A count of a history that the proxies do not see would pass for any amount of work.
    assert costs["replay elements"]["input"] >= len(events), "Unobserved replay input"
    for name in PROJECTED:
        size = len(getattr(replayed, name))
        assert 0 < size <= costs["projection elements"][name], f"Unobserved state: {name}"
    assert result == expected
    return costs


def _observed(what: str, plain: list[str]) -> None:
    """Copies of a plain collection are not counted, so none may replace a watched one."""
    assert not plain, f"Unobserved {what}: {', '.join(plain)}"


def _phase(name: str, work: Work) -> Costs:
    assert work.steps, f"Missing KN steps of {name}"
    return {
        f"{name} steps": Counter(work.steps_run),
        f"{name} elements": Counter(work.elements_read),
    }


def _growth(small: Costs, large: Costs) -> set[str]:
    return {name for name in small if large[name].total() >= MAX_RATIO * small[name].total()}


def _report(small: Costs, large: Costs) -> str:
    lines = [f"Counts for {GROWTH} times the history, with a limit of {MAX_RATIO} times the work:"]
    for name in small:
        lines.append(f"{name}: {small[name].total()} -> {large[name].total()}")
        lines += [
            f"  {source}: {small[name][source]} -> {count}"
            for source, count in large[name].most_common(REPORTED_SOURCES)
        ]
    return "\n".join(lines)


@pytest.mark.heavy
def test_replay_and_projection_work_grows_linearly_with_history(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger=__name__)
    small, large = _history(SMALL_RECORDS), _history(SMALL_RECORDS * GROWTH)
    assert len(projection.rows(state.replay(large))["matches"]) == SMALL_RECORDS * GROWTH
    costs = [_costs(events, monkeypatch) for events in (small, large)]
    assert costs == [_costs(events, monkeypatch) for events in (small, large)], "Unstable counts"
    report = _report(*costs)
    _LOG.info(report)
    assert _growth(*costs) == set(), report


type Plant = tuple[Any, Callable[..., Any], str, str]
REPLAY = (state, state.replay, "state.apply(event)")
EVENTS = (projection, projection._events, "_event_payload(event, result)")
HOLDINGS = (projection, projection._holdings, "holding = state.holdings[key]")
SCAN = "for _ in {}: pass"
# One fixed amount of extra work per event stays linear.
TAIL = "for _ in {}[-8:]: pass"
PLANTS: dict[str, tuple[tuple[Plant, ...], set[str]]] = {
    "nothing": ((), set()),
    "linear work": (
        ((*REPLAY, TAIL.format("state.events")), (*EVENTS, TAIL.format("events"))),
        set(),
    ),
    "replay scan": (
        ((*REPLAY, SCAN.format("state.events")),),
        {"replay steps", "replay elements"},
    ),
    "replay scan by number": (
        ((*REPLAY, SCAN.format("range(event.sequence)")),),
        {"replay steps"},
    ),
    "replay copy of the input": (((*REPLAY, "tuple(events)"),), {"replay elements"}),
    "replay copy of the state": (((*REPLAY, "list(state.events)"),), {"replay elements"}),
    "replay copy of an index": (
        ((*REPLAY, "dict(state.attributes.by_field.get('organization.name', {}))"),),
        {"replay elements"},
    ),
    "projection scan": (
        ((*EVENTS, SCAN.format("events")),),
        {"projection steps", "projection elements"},
    ),
    "projection scan by number": (
        ((*EVENTS, SCAN.format("range(event.sequence)")),),
        {"projection steps"},
    ),
    "projection copy of the state": (((*EVENTS, "tuple(events)"),), {"projection elements"}),
    "projection copy of an index": (
        ((*HOLDINGS, "dict(state.holdings)"),),
        {"projection elements"},
    ),
    "projection copy of the rows": (
        ((*EVENTS, "list(result['lifecycle_events'])"),),
        {"projection elements"},
    ),
}


def _plant(monkeypatch: pytest.MonkeyPatch, plant: Plant) -> None:
    """Add a statement after one line of a KN function, so that its steps count as KN steps."""
    module, function, line, statement = plant
    source, found = re.subn(
        rf"^( *){re.escape(line)}$",
        lambda match: f"{match[0]}\n{match[1]}{statement}",
        getsource(function),
        flags=re.MULTILINE,
    )
    assert found == 1, f"{function.__qualname__} has {found} lines {line!r}"
    defined: dict[str, Any] = {}
    exec(compile(source, function.__code__.co_filename, "exec"), vars(module), defined)
    monkeypatch.setattr(module, function.__name__, defined[function.__name__])


@pytest.mark.parametrize("name", PLANTS)
def test_work_that_grows_faster_than_history_is_found_in_its_phase(
    name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    plants, expected = PLANTS[name]
    for plant in plants:
        _plant(monkeypatch, plant)
    small, large = (
        _costs(_history(records), monkeypatch)
        for records in (PLANTED_RECORDS, PLANTED_RECORDS * GROWTH)
    )
    assert _growth(small, large) == expected, _report(small, large)


@pytest.mark.parametrize(
    ("hidden", "reason"),
    (("", "Unobserved state"), ("input", "Unobserved replay input"), ("rows", "Unobserved rows")),
)
def test_a_history_outside_the_measurement_fails(
    hidden: str, reason: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    watch, replay = Work.watch, state.replay

    def partly(work: Work, value: Any, name: str = "") -> Any:
        return value if name.partition(".")[0] == hidden else watch(work, value, name)

    def unwrapped(events: Any) -> state.State:
        return replay(getattr(events, "_items", events))

    if hidden == "input":
        monkeypatch.setattr(state, "replay", unwrapped)
    else:
        monkeypatch.setattr(Work, "watch", partly)
    with pytest.raises(AssertionError, match=reason):
        _costs(_history(PLANTED_RECORDS), monkeypatch)


@pytest.mark.parametrize(
    ("plant", "reason"),
    (
        (
            (*REPLAY, "state.positions = {**state.positions, event.event_id: event.sequence}"),
            "Unobserved state after replay: positions",
        ),
        (
            (*REPLAY, "state.attributes.by_field = dict(state.attributes.by_field)"),
            "Unobserved state after replay: attributes.by_field",
        ),
        (
            (*EVENTS, "result['source_versions'] = [*result['source_versions']]"),
            "Unobserved rows after projection: source_versions",
        ),
    ),
)
def test_a_rebound_collection_does_not_leave_the_measurement(
    plant: Plant, reason: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The first copy is counted. Later ones would read a plain collection unseen."""
    _plant(monkeypatch, plant)
    with pytest.raises(AssertionError, match=reason):
        _costs(_history(PLANTED_RECORDS), monkeypatch)
