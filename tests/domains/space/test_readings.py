"""What one source record states now, from its claims and the places of its withdrawn ones."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from kn.domains.space.readings import Reading, readings
from kn.evidence.model import Claim
from kn.evidence.records import Time
from kn.evidence.values import NumberValue
from kn.evidence.withdrawn import WithdrawnClaim
from kn.identity.tracking.slots import baseline
from tests.evidence.fixtures import T0, claim, withdrawn
from tests.identity.tracking_fixtures import (
    RECORD,
    MemoryClaims,
    delivery,
    linked_journal,
    package,
    price,
    track,
)

AMOUNT, COST = (
    "space.tariff_observation.recurring_amount",
    "space.tariff_observation.activation_cost",
)


def _version(number: int) -> str:
    return f"{number:064x}"


def _claim(field: str, number: int, day: int, after: Claim | None = None, **given: Any) -> Claim:
    """A claim of the version with the number of its day, unless another one is given."""
    version = _version(given.pop("version", day))
    return claim(
        field_id=field,
        value=NumberValue(number=number),
        source_version_id=version,
        recorded_at=T0 + timedelta(days=day),
        change_kind="added" if after is None else "changed",
        supersedes=None if after is None else after.key,
        **given,
    )


def _found(*claims: Claim, gone: tuple[WithdrawnClaim, ...] = ()) -> list[Reading]:
    """The readings of a record whose versions stand in the order of their numbers."""
    versions = {item.source_version_id for item in (*claims, *gone)}
    return readings(claims, gone, lambda item: sorted(versions).index(item.source_version_id))


def _numbers(*claims: Claim, gone: tuple[WithdrawnClaim, ...] = ()) -> list[list[int]]:
    found = _found(*claims, gone=gone)
    return [sorted(int(item.value.number) for item in reading.claims) for reading in found]  # type: ignore[union-attr]


def _month(number: int) -> Time:
    return Time(at=datetime(2026, number, 1, tzinfo=UTC), precision="month")


def test_a_correction_replaces_and_a_scheduled_change_adds_a_reading() -> None:
    amount, cost = _claim(AMOUNT, 50, 0), _claim(COST, 1, 0)
    planned = _claim(AMOUNT, 60, 1, amount, revision_kind="scheduled")
    corrected = _claim(COST, 2, 2, cost)
    postponed = _claim(AMOUNT, 61, 3, planned)
    assert _numbers(amount, cost) == [[1, 50]]
    assert _numbers(amount, cost, planned) == [[1, 50], [1, 60]]
    assert _numbers(amount, cost, planned, corrected) == [[2, 50], [2, 60]]
    assert _numbers(amount, cost, planned, corrected, postponed) == [[2, 50], [2, 61]]


def test_the_first_statement_of_a_field_schedules_nothing() -> None:
    first = _claim(AMOUNT, 50, 0, revision_kind="scheduled")
    assert _numbers(first, _claim(COST, 1, 0)) == [[1, 50]]


@pytest.mark.parametrize("arrival", [(1, 2), (2, 1)])
def test_scheduled_changes_keep_their_order_when_one_arrives_late(arrival: tuple[int, int]) -> None:
    first = _claim(AMOUNT, 50, 0)
    early, late = arrival
    second = _claim(AMOUNT, 60, early, first, revision_kind="scheduled", version=1)
    third = _claim(AMOUNT, 70, late, second, revision_kind="scheduled", version=2)
    assert _numbers(first, second, third, _claim(COST, 1, 0)) == [[1, 50], [1, 60], [1, 70]]


def test_a_field_that_a_scheduled_change_adds_is_not_in_the_reading_before_it() -> None:
    first = _claim(AMOUNT, 50, 0)
    added = _claim(COST, 5, 1, revision_kind="scheduled")
    planned = _claim(AMOUNT, 60, 1, first, revision_kind="scheduled")
    assert _numbers(first, added) == [[50], [5, 50]]
    assert _numbers(first, added, planned) == [[50], [5, 60]]
    # A correction states what was true before, so it reaches every reading.
    assert _numbers(first, planned, _claim(COST, 5, 2)) == [[5, 50], [5, 60]]


def test_a_renewed_part_of_a_scheduled_change_stays_in_its_reading() -> None:
    """Two later pages repeat what a withdrawn one scheduled. It is still one change."""
    amount, cost = _claim(AMOUNT, 50, 0), _claim(COST, 1, 0)
    lost = [
        _claim(AMOUNT, 60, 1, amount, revision_kind="scheduled"),
        _claim(COST, 2, 1, cost, revision_kind="scheduled"),
    ]
    renewed = [
        _claim(AMOUNT, 60, 2, amount, revision_kind="scheduled", renews=lost[0].key),
        _claim(COST, 2, 3, cost, revision_kind="scheduled", renews=lost[1].key),
    ]
    gone = tuple(withdrawn(item) for item in lost)
    assert _numbers(amount, cost, *renewed, gone=gone) == [[1, 50], [2, 60]]


def test_one_claim_gives_both_ends_of_the_validity_of_a_reading() -> None:
    january = {"valid_from": _month(1), "valid_to": _month(6)}
    first, cost = _claim(AMOUNT, 50, 0, **january), _claim(COST, 1, 0, **january)
    july: dict[str, Any] = {"valid_from": _month(7), "valid_to": None}
    moved = _claim(AMOUNT, 60, 1, first, **july)
    planned = _claim(AMOUNT, 60, 1, first, revision_kind="scheduled", **july)
    fixed = _claim(COST, 2, 2, cost, **july)
    assert _validity(first, cost) == [(1, 6)]
    # The end of the earlier statement does not belong to the start of the later one.
    assert _validity(first, cost, moved) == [(7, None)]
    # What a version after a scheduled change states says nothing about when the reading before held.
    assert _validity(first, cost, planned, fixed) == [(1, 6), (7, None)]


def _validity(*claims: Claim) -> list[tuple[int | None, int | None]]:
    found = []
    for reading in _found(*claims):
        assert reading.timed is not None
        ends = (reading.timed.valid_from, reading.timed.valid_to)
        found.append(tuple(None if end is None else end.at.month for end in ends))
    return found  # type: ignore[return-value]


def test_a_reading_names_what_only_a_withdrawn_page_stated() -> None:
    amount, cost = _claim(AMOUNT, 50, 0), _claim(COST, 1, 0)
    corrected = _claim(AMOUNT, 60, 1, amount)
    (found,) = _found(corrected, gone=(withdrawn(amount), withdrawn(cost)))
    assert (found.claims, found.withdrawn) == ((corrected,), {COST})
    assert _found(gone=(withdrawn(amount), withdrawn(cost))) == []


@pytest.mark.parametrize("arrival", [(1, 2), (2, 1)])
def test_a_late_version_that_repeats_a_newer_one_has_its_own_reading(
    tmp_path: Path, arrival: tuple[int, int]
) -> None:
    """It makes no claim, because the newer version states the same. Only its place is new."""
    planned = price("60").model_copy(update={"revision_kind": "scheduled"})
    stated = {1: (package("SOT-23"),), 2: (package("SOT-23"), planned)}
    (journal, _), held = linked_journal(tmp_path), MemoryClaims()
    for number in arrival:
        page = delivery(*stated[number], fetch=number, version=str(number), ordering="version")
        track(journal, held, page)
    known = baseline(journal.state(), RECORD)
    found = readings(
        held.claims.values(),
        (),
        lambda item: known.since((item.field_id, None), item.source_version_id, item.change_set_id),  # type: ignore[union-attr]
    )
    assert [sorted(item.original_value or "" for item in one.claims) for one in found] == [
        ["SOT-23"],
        ["60", "SOT-23"],
    ]
