"""What one source record states now, from its claims and the places of its withdrawn ones."""

from datetime import timedelta
from typing import Any

import pytest

from kn.domains.space.readings import readings
from kn.evidence.model import Claim
from kn.evidence.values import NumberValue
from tests.evidence.fixtures import T0, claim

AMOUNT, COST = (
    "space.tariff_observation.recurring_amount",
    "space.tariff_observation.activation_cost",
)


def _claim(field: str, number: int, day: int, after: Claim | None = None, **given: Any) -> Claim:
    version = f"{given.pop('version', day):064x}"
    return claim(
        field_id=field,
        value=NumberValue(number=number),
        source_version_id=version,
        recorded_at=T0 + timedelta(days=day),
        change_kind="added" if after is None else "changed",
        supersedes=None if after is None else after.key,
        **given,
    )


def _numbers(*claims: Claim) -> list[list[int]]:
    found = readings(claims, ())
    return [sorted(int(item.value.number) for item in reading) for reading in found]  # type: ignore[union-attr]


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
    second = _claim(AMOUNT, 60, early, first, revision_kind="scheduled", version=11)
    third = _claim(AMOUNT, 70, late, second, revision_kind="scheduled", version=12)
    assert _numbers(first, second, third, _claim(COST, 1, 0)) == [[1, 50], [1, 60], [1, 70]]
