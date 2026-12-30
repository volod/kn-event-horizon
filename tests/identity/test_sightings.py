"""A page that a source shows again keeps its later place in every order of arrival."""

from datetime import timedelta
from itertools import permutations, product

import pytest

from kn.identity.events import Event
from kn.identity.model import Seen
from kn.identity.tracking.delivery import Delivery, SetStatement, Statement
from tests.identity.test_late_versions import _claimed, _tracked
from tests.identity.tracking_fixtures import (
    DOCUMENTS,
    PACKAGE,
    PRICE,
    T0,
    MemoryClaims,
    delivery,
    documents,
    linked_journal,
    package,
    price,
    track,
)

# The page of 09:00 is seen again at 12:00, and another one was fetched in between.
PAGES = ("first", "other", "first")
SAYS = ("first", "other", "empty")
ORDERINGS = ("fetch", "updated")


@pytest.fixture(scope="module")
def linked(tmp_path_factory: pytest.TempPathFactory) -> tuple[Event, ...]:
    journal, _ = linked_journal(tmp_path_factory.mktemp("linked"))
    return journal.read()


def _page(number: int, says: str, ordering: str = "fetch") -> Delivery:
    said: tuple[Statement, ...] = {
        "first": (price("1"), package("SOT-1")),
        "other": (price("2"), package("SOT-1")),
        "empty": (Statement(field_id=PRICE, locator="/price"), package(None)),
    }[says]
    names = {"first": "ab", "other": "b", "empty": ""}[says]
    sets: tuple[SetStatement, ...] = (documents(*names),)
    changes = {}
    if ordering == "updated":
        changes = {"source_updated_at": T0 + timedelta(hours=number)}
    return delivery(*said, fetch=number, ordering=ordering, sets=sets, **changes)


@pytest.mark.parametrize("ordering", ORDERINGS)
@pytest.mark.parametrize("says", tuple(product(SAYS, repeat=3)), ids="-".join)
def test_every_order_of_three_pages_gives_the_same_current_claims(
    linked: tuple[Event, ...], says: tuple[str, ...], ordering: str
) -> None:
    items = [_page(number, word, ordering) for number, word in enumerate(says, 1)]
    expected = _claimed(_tracked(linked, items)[1])
    for order in permutations(items):
        journal, claims = _tracked(linked, order)
        assert _claimed(claims) == expected, [item.fetched_at.hour for item in order]
        _rebuilt(journal, claims, order)


def _rebuilt(journal, claims: MemoryClaims, items) -> None:
    """A replay of the deliveries in the order of their loads adds nothing and gives the same rows."""
    count, restored = len(journal.read()), MemoryClaims()
    for item in items:
        track(journal, restored, item)
    assert len(journal.read()) == count
    assert (restored.claims, restored.confirmations) == (claims.claims, claims.confirmations)


def test_a_late_page_between_two_sightings_does_not_become_current(
    linked: tuple[Event, ...],
) -> None:
    pages = [_page(number, word) for number, word in enumerate(PAGES, 1)]
    journal, claims = _tracked(linked, [pages[0], pages[2]])
    assert isinstance(journal.read()[-1].payload, Seen)
    late, _, _ = track(journal, claims, pages[1])
    assert late.outcome == "history"
    current = claims.current()
    assert current[PRICE].original_value == "1"
    assert current[PRICE].evidence.fetch_id == pages[2].fetch_id
    # What the late page repeats keeps its claim, and a further sighting confirms the new one.
    assert current[PACKAGE].evidence.fetch_id == pages[0].fetch_id
    _, rows, _ = track(journal, claims, _page(4, "first"))
    assert current[PRICE].key in {getattr(row, "claim_key", None) for row in rows}


def test_a_sighting_inside_the_span_of_a_page_stays_a_sighting(linked: tuple[Event, ...]) -> None:
    pages = [_page(number, "first") for number in range(1, 5)]
    journal, claims = _tracked(linked, [pages[0], pages[3], pages[1]])
    assert len(claims.claims) == 4 and isinstance(journal.read()[-1].payload, Seen)


def test_a_late_value_among_many_sightings_writes_few_rows(linked: tuple[Event, ...]) -> None:
    """The first sighting after the late page states the value again, and the last one repeats it."""
    pages = [_page(number, "first") for number in (1, *range(10, 60))]
    journal, claims = _tracked(linked, pages)
    before = len(claims.claims), len(claims.confirmations)
    _, _, written = track(journal, claims, _page(5, "other"))
    # The price and the member that the late page leaves out: their late claim, the one that states
    # the first page again and its last repeat. The other values are only confirmed.
    assert (len(claims.claims) - before[0], written) == (4, 4 + 2 + 2)
    price_now = claims.current()[PRICE]
    repeats = [row for row in claims.confirmations.values() if row.claim_key == price_now.key]
    assert price_now.observed_at == pages[1].fetched_at
    assert [row.observed_at for row in repeats] == [pages[-1].fetched_at]
    assert DOCUMENTS in claims.current()
