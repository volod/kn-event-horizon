"""A change that a source schedules gives the same values in every order of arrival."""

from datetime import UTC, datetime, timedelta
from itertools import permutations, product

import pytest

from kn.evidence.model import Claim
from kn.evidence.ranking import Context
from kn.evidence.records import Time
from kn.evidence.selection import Subject, select
from kn.evidence.supersession import eligible, retired
from kn.evidence.values import Missing
from kn.identity.events import Event
from kn.identity.tracking.delivery import Delivery, SetStatement, Statement
from tests.evidence.selection_fixtures import RANKS, policy
from tests.identity.test_late_versions import _tracked
from tests.identity.tracking_fixtures import (
    DOCUMENTS,
    PRICE,
    MemoryClaims,
    delivery,
    documents,
    linked_journal,
    price,
    track,
)

MONTHS = tuple(datetime(2026, month, 1, tzinfo=UTC) for month in range(1, 13))
MIDDLES = tuple(month + timedelta(days=14) for month in MONTHS)
# What a version says about the price: nothing, a value of its own, one that others repeat, an
# empty field, a change that starts later, or an end that comes later.
SAYS = ("omits", "plain", "same", "empty", "scheduled", "ends")
LATER = {"scheduled", "ends"}
# The planned task `late-middle-versions` owns these: a value corrects a change that starts
# later, and the scheduled version gets no claim when it arrives after that value.
CORRECTED = [("plain", "same"), ("scheduled", "ends"), ("plain",)]
CASES = [
    case
    for size in (2, 3)
    for case in product(SAYS, repeat=size)
    if LATER & {*case} and case not in product(*CORRECTED)
]


@pytest.fixture(scope="module")
def linked(tmp_path_factory: pytest.TempPathFactory) -> tuple[Event, ...]:
    journal, _ = linked_journal(tmp_path_factory.mktemp("linked"))
    return journal.read()


def _priced(amount: str, month: int, revision: str | None = None) -> Statement:
    start = Time(at=MONTHS[month - 1], precision="day")
    return price(amount).model_copy(update={"valid_from": start, "revision_kind": revision})


def _ending(month: int) -> Statement:
    start = Time(at=MONTHS[month - 1], precision="day")
    return Statement(field_id=PRICE, locator="/price", valid_from=start, revision_kind="scheduled")


def _said(number: int, says: str) -> tuple[Statement, ...]:
    return {
        "omits": (),
        "plain": (_priced(f"{number}.00", number),),
        "same": (_priced("9.00", 1),),
        "empty": (Statement(field_id=PRICE, locator="/price"),),
        "scheduled": (_priced(f"{number}.50", 4 + number, "scheduled"),),
        "ends": (_ending(4 + number),),
    }[says]


def _version(number: int, *statements: Statement, **changes: object) -> Delivery:
    return delivery(*statements, fetch=number, version=str(number), ordering="version", **changes)


def _values(claims: MemoryClaims, field: str = PRICE) -> list[str | None]:
    """The value without a valid time and in the middle of each month."""
    known = [item for item in claims.claims.values() if item.field_id == field]
    if not known:
        return []
    found: list[str | None] = []
    for time in (None, *MIDDLES):
        selected = select(
            Subject.of(known[0]),
            known,
            policy(),
            Context(ranks=RANKS),
            max(item.recorded_at for item in known),
            valid_time=time,
        )
        key = None if selected is None else selected.fact.claim_key
        found.append(None if key is None else _text(claims.claims[key]))
    return found


def _text(item: Claim) -> str | None:
    return None if isinstance(item.value, Missing) else item.original_value


@pytest.mark.parametrize("says", CASES, ids="-".join)
def test_a_scheduled_change_gives_the_same_values_in_every_order(
    linked: tuple[Event, ...], says: tuple[str, ...]
) -> None:
    items = [_version(number, *_said(number, word)) for number, word in enumerate(says, 1)]
    expected = _values(_tracked(linked, items)[1])
    for order in permutations(range(len(says))):
        journal, claims = _tracked(linked, [items[index] for index in order])
        assert _values(claims) == expected, order
        count = len(journal.read())
        restored = MemoryClaims()
        for index in order:
            track(journal, restored, items[index])
        assert len(journal.read()) == count
        assert (restored.claims, restored.confirmations) == (claims.claims, claims.confirmations)


def test_schedules_that_start_in_reverse_give_the_same_values_in_every_order(
    linked: tuple[Event, ...],
) -> None:
    """The newest version starts before the one that it follows, which still ends the first value."""
    items = [
        _version(1, _priced("1.00", 1)),
        _version(2, _priced("2.50", 7, "scheduled")),
        _version(3, _priced("3.50", 6, "scheduled")),
    ]
    expected = _in_force(_tracked(linked, items)[1])
    assert expected[5] == {"1.00", "3.50"} and expected[6] == {"3.50"}
    for order in permutations(items):
        assert _in_force(_tracked(linked, order)[1]) == expected


def _in_force(claims: MemoryClaims) -> list[set[str | None]]:
    """The values that no other one has replaced in the middle of each month."""
    return [
        {
            _text(item)
            for item in eligible(claims.claims.values(), time, retired(claims.claims, time))
        }
        for time in MIDDLES
    ]


def test_a_late_value_waits_for_nothing_when_the_scheduled_page_was_withdrawn(
    linked: tuple[Event, ...],
) -> None:
    """A rebuild keeps the identity of a withdrawn claim, which is all that the late value names."""
    items = [_version(1, *_said(1, "plain")), _version(2, *_said(2, "scheduled"))]
    journal, claims = _tracked(linked, [items[1], items[0]])
    (scheduled,) = (item for item in claims.claims.values() if item.revision_kind == "scheduled")
    restored = MemoryClaims()
    restored.claims[scheduled.key] = scheduled
    track(journal, restored, items[0])
    assert restored.claims == claims.claims


def _members(claims: MemoryClaims, time: datetime | None) -> list[str]:
    """The members in force, as an accumulate field selects them."""
    known = [item for item in claims.claims.values() if item.field_id == DOCUMENTS]
    if not known:
        return []
    selected = select(
        Subject.of(known[0]),
        known,
        policy(mode="accumulate"),
        Context(ranks=RANKS),
        max(item.recorded_at for item in known),
        valid_time=time,
    )
    keys = () if selected is None else selected.members
    return sorted(str(claims.claims[key].value) for key in keys)


def _set(number: int, says: str) -> dict[str, tuple[SetStatement, ...]]:
    """A set with one member that all versions share, and one that only some of them state."""
    shared = documents("shared", "other") if says != "without" else documents("other")
    if says == "scheduled":
        start = Time(at=MONTHS[3 + number], precision="day")
        change = {"valid_from": start, "revision_kind": "scheduled"}
        items = (shared.items[0].model_copy(update=change), *shared.items[1:])
        shared = shared.model_copy(update={"items": items})
    return {"sets": (shared,)}


SETS = [
    case
    for size in (2, 3)
    for case in product(("with", "without", "scheduled"), repeat=size)
    if "scheduled" in case and case != ("with", "scheduled", "with")
]


@pytest.mark.parametrize("says", SETS, ids="-".join)
def test_a_scheduled_change_of_a_set_member_gives_the_same_members_in_every_order(
    linked: tuple[Event, ...], says: tuple[str, ...]
) -> None:
    items = [_version(number, **_set(number, word)) for number, word in enumerate(says, 1)]
    ordered = _tracked(linked, items)[1]
    expected = [_members(ordered, time) for time in (None, *MIDDLES)]
    for order in permutations(range(len(says))):
        claims = _tracked(linked, [items[index] for index in order])[1]
        assert [_members(claims, time) for time in (None, *MIDDLES)] == expected, order
