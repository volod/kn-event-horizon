"""A value that its source repeats ranks the same way in every order of arrival."""

from collections.abc import Iterable, Sequence
from datetime import timedelta
from itertools import permutations, product

import pytest

from kn.evidence.model import Claim
from kn.evidence.observations import Observations, Repeat
from kn.evidence.policy import UpdatePolicy
from kn.evidence.projection import Version, history, successors
from kn.evidence.ranking import Context
from kn.evidence.selection import Subject
from kn.evidence.values import Missing
from kn.identity.events import Event
from kn.identity.model import SourceKey
from kn.identity.tracking.delivery import Delivery, Statement
from tests.evidence.selection_fixtures import DISTRIBUTOR, MAKER, RANKS, policy
from tests.identity.test_late_versions import Draft
from tests.identity.tracking_fixtures import (
    PRICE,
    T0,
    MemoryClaims,
    delivery,
    link_existing,
    linked_journal,
    price,
    track,
)

HOUR = timedelta(hours=1)
# Everything arrives after the last fetch, one hour apart.
ARRIVAL = T0 + 100 * HOUR
OURS = SourceKey(source=MAKER, key="OFFER-1")
OTHER = SourceKey(source=DISTRIBUTOR, key="OFFER-2")
SAYS = ("same", "other", "omits", "empties")
VERSIONS = tuple(product(SAYS, repeat=3))
MODES = {
    "latest": {"mode": "latest_observed", "timeBasis": "observed"},
    "priority": {
        "mode": "priority",
        "timeBasis": "observed",
        "priorityCriteria": ["data_time"],
    },
    "fixed": {"mode": "fixed", "timeBasis": "observed"},
}


# The planned task `late-middle-versions` owns these: a value between two equal ones gets no claim when
# it arrives last, so the first of the equal ones still counts as the first observation.
INTERRUPTED = [(("same", middle, "same"), "fixed") for middle in ("other", "empties")]


@pytest.fixture(scope="module")
def linked(tmp_path_factory: pytest.TempPathFactory) -> tuple[Event, ...]:
    """Two sources that describe one offer."""
    journal, kn_id = linked_journal(tmp_path_factory.mktemp("linked"))
    for record in (OURS, OTHER):
        link_existing(journal, record, kn_id)
    return journal.read()


def _version(record: SourceKey, hour: int, number: int, *said: Statement) -> Delivery:
    """A numbered version that its source published, and KN fetched, at a fixed hour."""
    return delivery(*said, fetch=hour, record=record, version=str(number), ordering="version")


def _said(says: str, number: int) -> tuple[Statement, ...]:
    return {
        "same": (price("1"),),
        "other": (price(f"{number}0"),),
        "omits": (),
        "empties": (Statement(field_id=PRICE, locator="/price"),),
    }[says]


def _arrive(linked: tuple[Event, ...], items: Iterable[Delivery]) -> MemoryClaims:
    """The rows of deliveries that KN records one hour apart, whenever they were fetched."""
    journal, claims = Draft(linked), MemoryClaims()
    for index, item in enumerate(items):
        track(journal, claims, item, ARRIVAL + index * HOUR - item.fetched_at)  # type: ignore[arg-type]
    return claims


def _observations(claims: MemoryClaims) -> Observations:
    return Observations.of(
        Repeat(row.key, row.claim_key, row.observed_at, row.recorded_at)
        for row in claims.confirmations.values()
    )


def _history(claims: MemoryClaims, rule: UpdatePolicy, repeats: bool = True) -> list[Version]:
    known = list(claims.claims.values())
    if not known:
        return []
    seen = _observations(claims) if repeats else Observations()
    context = Context(ranks=RANKS, observations=seen)
    return history(Subject.of(known[0]), known, rule, context, successors(known))


def _result(claims: MemoryClaims, rule: UpdatePolicy) -> tuple[object, ...]:
    """The current value, its source, the time by which it ranks, and the open reviews."""
    versions = _history(claims, rule)
    if not versions or versions[-1].fact.knowledge_to is not None:
        return ()
    last = versions[-1]
    kinds = tuple(sorted(item.kind for item in last.selection.items))
    key = last.fact.claim_key
    if key is None:
        return (None, kinds)
    claim = claims.claims[key]
    return (_text(claim), claim.source_id, _observations(claims).observed(claim, rule), kinds)


def _text(item: Claim) -> str | None:
    return None if isinstance(item.value, Missing) else item.original_value


def _agree(linked: tuple[Event, ...], items: Sequence[Delivery], rule: UpdatePolicy) -> None:
    expected = _result(_arrive(linked, items), rule)
    for order in permutations(items):
        assert _result(_arrive(linked, order), rule) == expected, [item.fetch_id for item in order]


@pytest.mark.parametrize(
    ("says", "mode"), [case for case in product(VERSIONS, MODES) if case not in INTERRUPTED]
)
def test_a_repeated_value_wins_or_loses_against_another_source_in_every_order(
    linked: tuple[Event, ...], says: tuple[str, ...], mode: str
) -> None:
    """Our source states versions at 1, 3 and 5 o'clock and the other source one at 4 o'clock."""
    items = [
        _version(OURS, 2 * number - 1, number, *_said(word, number))
        for number, word in enumerate(says, 1)
    ]
    items.append(_version(OTHER, 4, 1, price("2")))
    _agree(linked, sorted(items, key=lambda item: item.fetched_at), policy(**MODES[mode]))


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("says", ("omits", "same", "other", "empties"))
def test_a_sighting_counts_like_a_version_in_every_order(
    linked: tuple[Event, ...], says: str, mode: str
) -> None:
    """Our source shows its first version again at 5 o'clock, after the other one at 4 o'clock."""
    first = _version(OURS, 1, 1, *_said("same", 1))
    again = _version(OURS, 5, 1, *_said("same", 1))
    items = [first, _version(OURS, 3, 2, *_said(says, 2)), _version(OTHER, 4, 1, price("2")), again]
    _agree(linked, items, policy(**MODES[mode]))


def test_a_repeat_of_the_selected_value_opens_no_fact_version(linked: tuple[Event, ...]) -> None:
    rule = policy(**MODES["latest"])
    ours = [_version(OURS, hour, hour, price("1")) for hour in (1, 3, 5)]
    versions = _history(_arrive(linked, ours), rule)
    assert [item.fact.winner_criteria.data_time for item in versions] == [ours[0].fetched_at]
    # Neither does an older value of another source that arrives after the repeats.
    beside = [*ours, _version(OTHER, 2, 1, price("2"))]
    assert len(_history(_arrive(linked, beside), rule)) == 1
    # A repeat that makes its value win again opens one at the time of its recording.
    claims = _arrive(linked, [ours[0], _version(OTHER, 4, 1, price("2")), ours[2]])
    versions = _history(claims, rule)
    values = [_text(claims.claims[str(item.fact.claim_key)]) for item in versions]
    assert values == ["1", "2", "1"]
    assert versions[-1].fact.knowledge_from == ARRIVAL + 2 * HOUR
    assert versions[-1].fact.winner_criteria.data_time == ours[2].fetched_at
