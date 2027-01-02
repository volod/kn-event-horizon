"""Versions of one record that arrive in any order give the same current claims and facts."""

from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from datetime import timedelta
from itertools import permutations, product
from pathlib import Path
from typing import Any

import pytest

from kn.evidence.model import Claim, Confirmation
from kn.evidence.projection import history, subjects, successors
from kn.evidence.ranking import Context
from kn.evidence.supersession import followers, predecessors
from kn.evidence.values import Missing
from kn.identity.events import Event
from kn.identity.journal import Journal, JournalDraft
from kn.identity.model import Seen
from kn.identity.state import State, replay
from kn.identity.tracking.changes import prepare
from kn.identity.tracking.delivery import Delivery, SetStatement, Statement
from tests.every_case import every_case
from tests.evidence.selection_fixtures import RANKS, policy
from tests.identity.tracking_fixtures import (
    ACTOR,
    DOCUMENTS,
    FRAGMENT,
    PACKAGE,
    PRICE,
    RECORD,
    T0,
    MemoryClaims,
    delivery,
    documents,
    link,
    linked_journal,
    merge,
    package,
    price,
    track,
)

ORDERS = tuple(permutations(range(3)))
# What a version says about the package: nothing, a value of its own, or an empty field.
SAYS = ("omits", "states", "empties")
CASES = (
    *permutations(SAYS),
    ("states", "states", "empties"),
    ("states", "empties", "states"),
    ("empties", "states", "states"),
    ("states", "omits", "states"),
)
HANDLING = ("review", "allow_clear")
PLAIN = ("states", "states", "empties")
type Step = Delivery | Callable[[Journal], None]


def _said(number: int, says: str) -> tuple[Statement, ...]:
    if says == "omits":
        return ()
    return (package(f"SOT-{number}" if says == "states" else None),)


def _version(number: int, ordering: str, *statements: Statement, **changes: Any) -> Delivery:
    """Version `number` of the record. Under `version` ordering its fetch time says nothing."""
    named = {"version": str(number)} if ordering == "version" else {}
    return delivery(*statements, fetch=number, ordering=ordering, **named, **changes)


def _arrived(items: Sequence[Delivery], order: Sequence[int], ordering: str) -> list[Delivery]:
    """The versions in one order of arrival. Numbered versions are fetched as they arrive."""
    found = [items[index] for index in order]
    if ordering == "fetch":
        return found
    return [
        item.model_copy(update={"fetched_at": T0 + timedelta(hours=hour)})
        for hour, item in enumerate(found, 1)
    ]


class Draft:
    """A journal in memory, because the order cases replay a thousand short histories."""

    def __init__(self, events: tuple[Event, ...]) -> None:
        self.draft = JournalDraft(replay(events))

    @contextmanager
    def locked(self) -> Iterator[JournalDraft]:
        yield self.draft

    def state(self) -> State:
        return self.draft.state

    def read(self) -> tuple[Event, ...]:
        return self.draft.events


@pytest.fixture(scope="module")
def linked(tmp_path_factory: pytest.TempPathFactory) -> tuple[Event, ...]:
    journal, _ = linked_journal(tmp_path_factory.mktemp("linked"))
    return journal.read()


def _tracked(source: Path | tuple[Event, ...], steps: Sequence[Step]) -> tuple[Any, MemoryClaims]:
    journal: Any = linked_journal(source)[0] if isinstance(source, Path) else Draft(source)
    claims = MemoryClaims()
    for step in steps:
        if isinstance(step, Delivery):
            track(journal, claims, step)
        else:
            step(journal)
    return journal, claims


def _claimed(claims: MemoryClaims) -> dict[tuple[str, str | None], str | None]:
    """The value of each current claim by field and set member; none for an emptied one."""
    replaced = {first for first, _ in followers(claims.claims.values())}
    found: dict[tuple[str, str | None], str | None] = {}
    for key, item in claims.claims.items():
        if key in replaced:
            continue
        slot = (item.field_id, item.source_item_key)
        assert slot not in found, "a record has one current claim for a field or a set member"
        found[slot] = _text(item)
    return found


def _text(item: Claim) -> str | None:
    return None if isinstance(item.value, Missing) else str(item.value.model_dump(mode="json"))


def _facts(journal: Journal, claims: MemoryClaims, **changes: Any) -> dict[str, object]:
    """The current fact of each field: its owner, values, open reviews and state."""
    state = journal.state()
    known = list(claims.claims.values())
    context = Context(ranks=RANKS, resolve=state.resolve, positions=state.positions)
    grouped, unplaced = subjects(known, state.resolve)
    assert not unplaced
    result: dict[str, object] = {}
    for subject, values in grouped.items():
        versions = history(subject, values, policy(**changes), context, successors(known))
        if versions and (last := versions[-1]).fact.knowledge_to is None:
            fact = last.fact
            result[subject.field_id] = (
                state.resolve(_owner(state)) == (subject.kn_id,),
                sorted(str(_text(claims.claims[key])) for key in last.selection.members),
                fact.unresolved_reason,
                fact.verification_state,
                sorted(item.kind for item in last.selection.items),
            )
    return result


def _owner(state: Any) -> str:
    owner = state.link_owner(RECORD)
    assert owner is not None
    return str(owner)


@pytest.mark.parametrize("ordering", ["version", "fetch"])
@every_case("says", CASES)
def test_every_order_of_three_partial_versions_gives_the_same_claims_and_facts(
    linked: tuple[Event, ...], says: tuple[str, ...], ordering: str
) -> None:
    items = [
        _version(number, ordering, price(f"{number}.00"), *_said(number, word))
        for number, word in enumerate(says, 1)
    ]
    found = []
    for order in ORDERS:
        journal, claims = _tracked(linked, _arrived(items, order, ordering))
        facts = [_facts(journal, claims, emptyValueHandling=item) for item in HANDLING]
        found.append((_claimed(claims), facts))
    assert all(item == found[0] for item in found)
    claimed, (reviewed, _) = found[0]
    values = [number for number, word in enumerate(says, 1) if word == "states"]
    stated = [word for word in says if word != "omits"]
    assert (PACKAGE in reviewed) == bool(values)
    if values:
        emptied = stated[-1] == "empties"
        assert (claimed[PACKAGE, None] is None) == emptied, "an emptied field stays empty"
        (_, (value,), _, _, opened) = reviewed[PACKAGE]  # type: ignore[misc]
        assert f"SOT-{values[-1]}" in value and opened == ["empty_claim"] * emptied


def test_a_late_middle_value_is_the_one_that_the_emptied_claim_holds(tmp_path: Path) -> None:
    items = [
        _version(1, "version", package("SOT-1")),
        _version(2, "version", package("SOT-2")),
        _version(3, "version", package(None)),
    ]
    journal, claims = _tracked(tmp_path, [items[0], items[2]])
    late, rows, _ = track(journal, claims, items[1])
    assert late.outcome == "history"
    (value,) = rows
    (emptied,) = (item for item in claims.claims.values() if isinstance(item.value, Missing))
    versions = {item.version: key for key, item in journal.state().versions.items()}
    assert isinstance(value, Claim) and value.change_set_id == late.change_set_id
    assert (value.source_version_id, emptied.source_version_id) == (versions["2"], versions["3"])
    # The late value stands between the first one and the empty statement.
    assert (value.supersedes, value.precedes) == (emptied.supersedes, emptied.key)
    assert predecessors(claims.claims.values())[emptied.key] == value.key
    # The newest version is seen again and confirms its claim.
    again = items[2].model_copy(update={"fetch_id": delivery(fetch=9).fetch_id})
    _, (confirmed,), _ = track(journal, claims, again)
    assert getattr(confirmed, "claim_key", None) == emptied.key


SETS = ("ab", "b", "", None)


@pytest.mark.parametrize("first", SETS)
def test_every_order_of_three_set_statements_gives_the_same_members(
    linked: tuple[Event, ...], first: str | None
) -> None:
    for others in product(SETS, repeat=2):
        _check_sets(linked, (first, *others))


def _check_sets(linked: tuple[Event, ...], says: tuple[str | None, ...]) -> None:
    items = [
        _version(number, "version", price("1.00"), **_set(names))
        for number, names in enumerate(says, 1)
    ]
    found = []
    for order in ORDERS:
        journal, claims = _tracked(linked, _arrived(items, order, "version"))
        found.append((_claimed(claims), _facts(journal, claims, mode="accumulate").get(DOCUMENTS)))
    assert all(item == found[0] for item in found), says


def _set(names: str | None) -> dict[str, tuple[SetStatement, ...]]:
    return {} if names is None else {"sets": (documents(*names),)}


@pytest.mark.parametrize("at", range(4), ids="merged-after-{}".format)
@pytest.mark.parametrize("says", [("states", "omits", "empties"), ("states", "states", "omits")])
def test_the_survivor_of_a_merge_gets_the_same_claims_in_every_order(
    tmp_path: Path, says: tuple[str, ...], at: int
) -> None:
    items = [_version(number, "version", *_said(number, word)) for number, word in enumerate(says)]

    def merged(journal: Journal) -> None:
        owner = _owner(journal.state())
        merge(journal, owner, link(journal, RECORD.model_copy(update={"key": "OFFER-00099"})))

    found = []
    for order in ORDERS:
        steps: list[Step] = [*_arrived(items, order, "version")]
        steps.insert(at, merged)
        path = tmp_path / "".join(map(str, order))
        path.mkdir()
        journal, claims = _tracked(path, steps)
        found.append((_claimed(claims), _facts(journal, claims)))
    assert all(item == found[0] for item in found)
    assert found[0][1][PACKAGE][0], "the fact belongs to the survivor"  # type: ignore[index]


@every_case("order", ORDERS)
def test_no_order_opens_a_conflict_between_the_versions_of_one_record(
    tmp_path: Path, order: tuple[int, ...]
) -> None:
    """The loader records a claim at the time of its fetch, which is earlier for a late version."""
    items = [_version(number, "fetch", *_said(number, word)) for number, word in enumerate(PLAIN)]
    journal, _ = linked_journal(tmp_path)
    claims = MemoryClaims()
    for index in order:
        track(journal, claims, items[index], delay=timedelta())
    state, known = journal.state(), list(claims.claims.values())
    context = Context(ranks=RANKS, resolve=state.resolve, positions=state.positions)
    ((subject, values),) = subjects(known, state.resolve)[0].items()
    versions = history(subject, values, policy(), context, successors(known))
    assert {item.kind for fact in versions for item in fact.selection.items} == {"empty_claim"}


def test_a_repeated_late_delivery_adds_nothing(tmp_path: Path) -> None:
    items = [_version(1, "version", package("SOT-1")), _version(2, "version", package(None))]
    journal, claims = _tracked(tmp_path, [items[1]])
    first, _, written = track(journal, claims, items[0])
    count, stored = len(journal.read()), dict(claims.claims)
    assert written == 2
    again, rows, written = track(journal, claims, items[0])
    assert (again, rows, written) == (first, (), 0) and len(journal.read()) == count
    # Another fetch of the late version is a sighting: it makes no claim and confirms its own one.
    later = items[0].model_copy(update={"fetch_id": delivery(fetch=9).fetch_id})
    tracked, (confirmed,), _ = track(journal, claims, later)
    (value,) = (key for key, item in stored.items() if item.original_value == "SOT-1")
    assert (tracked.outcome, claims.claims) == ("seen", stored)
    assert isinstance(confirmed, Confirmation) and confirmed.claim_key == value
    assert isinstance(journal.read()[-1].payload, Seen)


@every_case("says", CASES)
def test_an_interrupted_version_is_finished_after_the_other_versions(
    linked: tuple[Event, ...], says: tuple[str, ...]
) -> None:
    items = [_version(number, "version", *_said(number, word)) for number, word in enumerate(says)]
    whole = _tracked(linked, items)
    for stopped in range(3):
        journal, claims = _tracked(linked, [])
        with journal.locked() as locked:
            _, events = prepare(locked, items[stopped], actor=ACTOR)
            locked.append_batch(events[:1])
        others = [item for item in items if item is not items[stopped]]
        for item in (*others, items[stopped]):
            track(journal, claims, item)
        assert _claimed(claims) == _claimed(whole[1])
        assert _facts(journal, claims) == _facts(*whole)


@every_case("says", CASES)
def test_a_rebuild_in_the_order_of_the_loads_restores_the_same_rows(
    linked: tuple[Event, ...], says: tuple[str, ...]
) -> None:
    """A clock that was set back gives a load order that the captures do not have."""
    items = [_version(number, "fetch", *_said(number, word)) for number, word in enumerate(says)]
    for order in ORDERS:
        arrived = _arrived(items, order, "fetch")
        journal, claims = _tracked(linked, arrived)
        count = len(journal.read())
        restored = MemoryClaims()
        for item in arrived:
            track(journal, restored, item)
        assert len(journal.read()) == count
        assert (restored.claims, restored.confirmations) == (claims.claims, claims.confirmations)


def test_the_newer_version_empties_a_late_value_whose_own_page_is_gone(tmp_path: Path) -> None:
    """After a withdrawal only the identity of the late claim is left, and its page cannot replay."""
    items = [
        _version(1, "version", package("SOT-1")),
        _version(2, "version", package("SOT-2")),
        _version(3, "version", package(None)),
    ]
    journal, claims = _tracked(tmp_path, [items[0], items[2], items[1]])
    events = journal.read()
    late = {key: item for key, item in claims.claims.items() if item.original_value == "SOT-2"}
    assert len(late) == 1
    restored = MemoryClaims()
    restored.claims.update(late)
    for item in (items[0], items[2]):
        track(journal, restored, item)
    assert restored.claims == claims.claims and journal.read() == events
    # A late page that is only not replayed yet makes both claims itself.
    ordered = MemoryClaims()
    for item in (items[0], items[2]):
        track(journal, ordered, item)
    assert len(ordered.claims) == 2


def test_a_late_version_of_a_fragment_claims_through_the_link_of_its_parent(tmp_path: Path) -> None:
    items = [
        _version(1, "version", price("0.95"), package("SOT-1"), record=FRAGMENT, parent=RECORD),
        _version(2, "version", price("0.90"), record=FRAGMENT, parent=RECORD),
    ]
    journal, claims = _tracked(tmp_path, [items[1]])
    tracked, rows, _ = track(journal, claims, items[0])
    assert {row.field_id for row in rows if isinstance(row, Claim)} == {PACKAGE, PRICE}
    assert {row.kn_id for row in rows if isinstance(row, Claim)} == {tracked.kn_id}
    assert claims.current(FRAGMENT)[PRICE].original_value == "0.90"


def test_a_late_set_changes_nothing_when_a_newer_version_states_one_value(tmp_path: Path) -> None:
    single = Statement(field_id=DOCUMENTS, value=price("7").value, locator="/documents")
    newer = _version(2, "version", single)
    journal, claims = _tracked(tmp_path, [newer])
    before = dict(claims.claims)
    late = _version(1, "version", sets=(documents("a"),))
    tracked, rows, _ = track(journal, claims, late)
    assert rows == () and claims.claims == before
    assert [item.change for item in tracked.changes] == ["outdated"]
    # The field still takes one value.
    changed = Statement(field_id=DOCUMENTS, value=price("8").value, locator="/documents")
    _, (claim,), _ = track(journal, claims, _version(3, "version", changed))
    assert isinstance(claim, Claim) and claim.supersedes in before
