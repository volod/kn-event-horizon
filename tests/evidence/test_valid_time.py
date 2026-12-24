"""Selection at an explicit valid time keeps the value still in force."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from kn.evidence.model import Claim
from kn.evidence.records import Time
from kn.evidence.selection import Subject, select
from tests.evidence.selection_fixtures import (
    AGGREGATOR,
    CONTEXT,
    MAKER,
    choose,
    policy,
    reviewed,
    stated,
)

JAN = datetime(2026, 1, 1, tzinfo=UTC)
FEB = datetime(2026, 2, 1, tzinfo=UTC)
MAR = datetime(2026, 3, 1, tzinfo=UTC)
APR = datetime(2026, 4, 1, tzinfo=UTC)
MAY = datetime(2026, 5, 1, tzinfo=UTC)
MID_FEB = datetime(2026, 2, 15, tzinfo=UTC)
MID_MAR = datetime(2026, 3, 15, tzinfo=UTC)
MID_APR = datetime(2026, 4, 15, tzinfo=UTC)
MID_MAY = datetime(2026, 5, 15, tzinfo=UTC)


def _time(instant: datetime | None) -> Time | None:
    return None if instant is None else Time(at=instant, precision="month")


def _claim(
    value: str,
    *,
    valid_from: datetime | None,
    recorded: datetime,
    valid_to: datetime | None = None,
    source: str = MAKER,
    record: str = "tariff",
    **changes: Any,
) -> Claim:
    changes.setdefault("fetched_at", recorded - timedelta(hours=1))
    return stated(
        source,
        value,
        record=record,
        at=recorded,
        valid=valid_from,
        valid_to=_time(valid_to),
        **changes,
    )


def _successor(previous: Claim, value: str, **changes: Any) -> Claim:
    recorded = changes.pop("recorded", previous.recorded_at + timedelta(days=20))
    valid_from = changes.pop("valid_from", MAR)
    changes.setdefault("change_kind", "changed")
    return _claim(
        value,
        valid_from=valid_from,
        recorded=recorded,
        supersedes=previous.key,
        source_version_id=previous.source_version_id[:-1] + "2",
        **changes,
    )


def _selected(
    claims: list[Claim], valid: datetime | None, known: datetime | None = None
) -> str | None:
    visible = claims if known is None else [item for item in claims if item.recorded_at <= known]
    result = select(
        Subject.of(visible[0]),
        visible,
        policy(),
        CONTEXT,
        known or max(item.recorded_at for item in visible),
        valid_time=valid,
    )
    if result is None or result.fact.claim_key is None:
        return None
    winner = next(item for item in visible if item.key == result.fact.claim_key)
    return format(winner.value.number.normalize(), "f")  # type: ignore[union-attr]


def test_a_scheduled_successor_leaves_the_predecessor_in_force_until_it_starts() -> None:
    first = _claim("10", valid_from=JAN, recorded=JAN)
    second = _successor(first, "12", revision_kind="scheduled", recorded=FEB, valid_from=MAR)
    claims = [first, second]
    assert _selected(claims, MID_FEB) == "10"
    assert _selected(claims, MID_MAR) == "12"


def test_a_correction_supersedes_at_every_valid_time() -> None:
    first = _claim("10", valid_from=JAN, recorded=JAN)
    unknown_start = _successor(first, "12", revision_kind="correction", valid_from=None)
    dated = _successor(first, "12", revision_kind="correction", valid_from=JAN)
    moved = _successor(first, "12", revision_kind="correction", valid_from=MAR)
    assert _selected([first, unknown_start], MID_FEB) == "12"
    assert _selected([first, dated], MID_FEB) == "12"
    assert _selected([first, moved], MID_FEB) is None


def test_a_corrected_schedule_and_a_postponed_change_keep_the_prior_value() -> None:
    first = _claim("10", valid_from=JAN, recorded=JAN)
    scheduled = _successor(first, "12", revision_kind="scheduled", recorded=FEB, valid_from=MAR)
    postponed = _successor(
        scheduled,
        "12",
        revision_kind="correction",
        recorded=FEB + timedelta(days=10),
        valid_from=APR,
    )
    claims = [first, scheduled, postponed]
    assert _selected(claims, MID_MAR) == "10"
    assert _selected(claims, MID_APR) == "12"


def test_a_scheduled_change_with_two_corrections_starts_at_the_earliest_one() -> None:
    """Every current correction of a scheduled change can start it, as `claims_as_of` reads it."""
    first = _claim("10", valid_from=JAN, recorded=JAN)
    scheduled = _successor(first, "12", revision_kind="scheduled", recorded=FEB, valid_from=MAR)
    postponed = _successor(
        scheduled,
        "12",
        revision_kind="correction",
        recorded=FEB + timedelta(days=5),
        valid_from=APR,
    )
    backdated = _claim(
        "11",
        valid_from=JAN,
        recorded=FEB + timedelta(days=9),
        supersedes=scheduled.key,
        change_kind="changed",
        revision_kind="correction",
        source_version_id=scheduled.source_version_id[:-1] + "3",
    )
    claims = [first, scheduled, postponed, backdated]
    assert _selected(claims, MID_FEB) == "11"
    assert _selected(claims, MID_APR) == "12"
    assert _selected(list(reversed(claims)), MID_FEB) == "11"


def test_a_predecessor_does_not_revive_after_a_scheduled_successor_ends() -> None:
    first = _claim("10", valid_from=JAN, recorded=JAN)
    second = _successor(
        first, "12", revision_kind="scheduled", recorded=FEB, valid_from=MAR, valid_to=APR
    )
    assert _selected([first, second], MID_MAY) is None


def test_knowledge_time_before_the_successor_keeps_the_predecessor() -> None:
    first = _claim("10", valid_from=JAN, recorded=JAN)
    second = _successor(first, "12", revision_kind="scheduled", recorded=FEB, valid_from=MAR)
    assert _selected([first, second], MID_MAR, known=JAN + timedelta(days=10)) == "10"


def test_a_future_claim_from_another_source_cannot_win_before_its_valid_from() -> None:
    current = _claim("10", valid_from=JAN, recorded=JAN, source=MAKER, record="a")
    future = _claim(
        "12",
        valid_from=MAR,
        recorded=FEB,
        source=AGGREGATOR,
        record="b",
        fetched_at=FEB,
    )
    rule = policy(mode="latest_observed", timeBasis="valid_from")
    before = select(
        Subject.of(current),
        [current, future],
        rule,
        CONTEXT,
        future.recorded_at,
        valid_time=MID_FEB,
    )
    after = select(
        Subject.of(current),
        [current, future],
        rule,
        CONTEXT,
        future.recorded_at,
        valid_time=MID_MAR,
    )
    assert before is not None and before.fact.claim_key == current.key
    assert after is not None and after.fact.claim_key == future.key


def test_unknown_revision_kind_is_a_correction() -> None:
    first = _claim("10", valid_from=JAN, recorded=JAN)
    second = _successor(first, "12", valid_from=MAR)
    assert second.revision_kind is None
    assert _selected([first, second], MID_FEB) is None


def test_a_query_without_a_valid_time_keeps_the_latest_recorded_claim() -> None:
    first = _claim("10", valid_from=JAN, recorded=JAN)
    second = _successor(first, "12", revision_kind="scheduled", recorded=FEB, valid_from=MAR)
    latest = choose([first, second])
    explicit = select(
        Subject.of(first), [first, second], policy(), CONTEXT, second.recorded_at, valid_time=None
    )
    assert latest is not None and explicit is not None
    assert latest.fact.claim_key == second.key == explicit.fact.claim_key


def test_selection_at_a_valid_time_is_independent_of_arrival_order() -> None:
    first = _claim("10", valid_from=JAN, recorded=JAN)
    second = _successor(first, "12", revision_kind="scheduled", recorded=FEB, valid_from=MAR)
    forward = _selected([first, second], MID_FEB)
    backward = _selected([second, first], MID_FEB)
    assert forward == backward == "10"


@pytest.mark.parametrize("kind", ["planned", "future"])
def test_an_unknown_revision_kind_value_is_refused(kind: str) -> None:
    first = _claim("10", valid_from=JAN, recorded=JAN)
    with pytest.raises(ValueError, match="revision"):
        _successor(first, "12", revision_kind=kind, valid_from=MAR)


def test_a_decided_successor_keeps_the_review_revision_kind() -> None:
    first = _claim("10", valid_from=JAN, recorded=JAN)
    decided = _successor(
        first,
        "12",
        change_kind="decided",
        decision_ref="review:schedule-1",
        revision_kind="scheduled",
        recorded=FEB,
        valid_from=MAR,
    )
    accepted = reviewed(decisions={"review:schedule-1": FEB})
    assert decided.revision_kind == "scheduled"
    before = select(
        Subject.of(first),
        [first, decided],
        policy(),
        accepted,
        decided.recorded_at,
        valid_time=MID_FEB,
    )
    after = select(
        Subject.of(first),
        [first, decided],
        policy(),
        accepted,
        decided.recorded_at,
        valid_time=MID_MAR,
    )
    assert before is not None and before.fact.claim_key == first.key
    assert after is not None and after.fact.claim_key == decided.key
