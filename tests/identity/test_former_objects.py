"""A record whose link has closed resolves by the present state of the object that it belonged to."""

import pytest

from kn.identity.claim_placement import claim_owner
from kn.identity.events import Event
from kn.identity.matching.former import record_owners
from kn.identity.matching.resolve import resolve
from kn.identity.model import (
    Link,
    Merge,
    Mint,
    Payload,
    Reclassify,
    Restore,
    Retire,
    SourceKey,
    Split,
    Unlink,
    Version,
)
from kn.identity.state import State, replay
from tests.identity.fixtures import NOW, A, B, C
from tests.identity.test_matching import observation, profile
from tests.identity.test_state import append
from tests.sample_keys import archive_id

# No declared pair names this class, so an object can have it together with every other one.
ORGANIZATION, OPERATOR = "core.organization", "fixture.operator"
RECORD = observation({}).record
OTHER = SourceKey(source="fixture:other", key="1")
NAME = {"organization.name": "Example Instruments"}
CONFIG = profile()


def _state(*payloads: Payload) -> State:
    events: tuple[Event, ...] = ()
    for payload in payloads:
        events = append(events, payload)
    return replay(events)


def _mint(kn_id: str, entity_class: str = ORGANIZATION, anchor: SourceKey | None = None) -> Mint:
    anchor = anchor or SourceKey(source="fixture:known", key=kn_id)
    return Mint(kn_id=kn_id, entity_class=entity_class, anchor=anchor)


def _linked(kn_id: str = A) -> tuple[Payload, ...]:
    """A record that a review linked, so it is not the anchor of the object."""
    return _mint(kn_id), Link(record=RECORD, kn_id=kn_id, method="review_decision")


def _outcome(state: State) -> tuple[str, str, str | None]:
    match = resolve(state, CONFIG, observation(NAME))
    return match.decision, match.trace.route, match.selected


@pytest.mark.parametrize("anchor", [True, False])
def test_a_record_of_a_retired_object_never_mints(anchor: bool) -> None:
    link = Link(record=RECORD, kn_id=A, method="existing_link")
    known = (_mint(A, anchor=RECORD), link) if anchor else _linked()
    assert _outcome(_state(*known, Retire(kn_id=A))) == ("left_out", "retired", None)
    restored = _state(*known, Retire(kn_id=A), Restore(kn_id=A))
    assert _outcome(restored) == ("link", "existing_link", A)


def test_a_record_follows_its_restored_object_into_a_merge() -> None:
    changes = (Retire(kn_id=A), Restore(kn_id=A), Merge(kn_id=A, survivor=B))
    assert _outcome(_state(*_linked(), _mint(B), *changes)) == ("link", "existing_link", B)
    assert _outcome(_state(*_linked(), _mint(B), *changes, Retire(kn_id=B))) == (
        "left_out",
        "retired",
        None,
    )


def test_a_person_chooses_between_the_successors_of_a_split() -> None:
    changes = (Retire(kn_id=A), Restore(kn_id=A), Split(kn_id=A, successors=(B, C)))
    state = _state(*_linked(), _mint(B), _mint(C), *changes)
    match = resolve(state, CONFIG, observation(NAME))
    assert (match.decision, match.trace.route) == ("review", "conflict")
    assert {item.kn_id for item in match.candidates} == {B, C}


def test_a_record_of_a_reclassified_object_stays_with_it() -> None:
    state = _state(*_linked(), Reclassify(kn_id=A, added=OPERATOR, ended=ORGANIZATION))
    assert _outcome(state) == ("link", "existing_link", A)


def test_a_record_that_changes_its_own_class_stays_with_its_object() -> None:
    state = _state(_mint(A, OPERATOR), Link(record=RECORD, kn_id=A, method="review_decision"))
    assert _outcome(state) == ("link", "existing_link", A)


def test_a_record_that_a_person_unlinked_belongs_to_no_object() -> None:
    state = _state(*_linked(), Unlink(record=RECORD, kn_id=A))
    assert record_owners(state, RECORD) == ()
    assert _outcome(state)[0] == "mint"


def _claim_owner(*payloads: Payload) -> str | None:
    """The object of a claim that the record stated right after its first link to A."""
    at = next(n for n, item in enumerate(payloads) if isinstance(item, Link) and item.kn_id == A)
    stated = Version(
        record=RECORD,
        version="1",
        content_digest="a" * 64,
        field_hashes=(),
        observed_at=NOW,
        fetch_id=archive_id("fixture"),
        archive_record_id=archive_id("fixture"),
        code_digest="c" * 64,
    )
    state = _state(*payloads[: at + 1], stated, *payloads[at + 1 :])
    (version_id,) = state.versions
    return claim_owner(state, A, RECORD.record_id, version_id)


SPLIT = (Retire(kn_id=A), Restore(kn_id=A), Split(kn_id=A, successors=(B, C)))


def test_the_latest_choice_after_a_split_owns_the_earlier_claims() -> None:
    """Only a new link moves them: a retirement or an unlink takes none away."""
    split = (*_linked(), _mint(B), _mint(C), *SPLIT)
    first = Link(record=RECORD, kn_id=B, method="review_decision")
    undone = (first, Unlink(record=RECORD, kn_id=B))
    assert _claim_owner(*split) is None
    assert _claim_owner(*split, first) == _claim_owner(*split, *undone) == B
    assert _claim_owner(*split, first, Retire(kn_id=B)) == B
    again = Link(record=RECORD, kn_id=C, method="review_decision")
    assert _claim_owner(*split, *undone, again) == C


def test_a_link_that_ended_before_the_split_is_no_choice() -> None:
    """The record was moved away from B, before or after it stated the claim about A."""

    def link(kn_id: str) -> Link:
        return Link(record=RECORD, kn_id=kn_id, method="review_decision")

    def unlink(kn_id: str) -> Unlink:
        return Unlink(record=RECORD, kn_id=kn_id)

    known = (_mint(A), _mint(B), _mint(C))
    before = (*known, link(B), unlink(B), link(A))
    between = (*known, link(A), unlink(A), link(B), unlink(B), link(A))
    for moved in (before, between):
        assert _claim_owner(*moved, *SPLIT) is None
        assert _claim_owner(*moved, *SPLIT, link(C)) == C
    # A record that B still holds at the split belongs to B.
    assert _claim_owner(*known, link(A), unlink(A), link(B), *SPLIT) == B


def test_a_link_to_an_object_that_became_a_successor_later_is_no_choice() -> None:
    other = "kn:019b76da-a800-7000-8000-0000000000d1"
    link = Link(record=RECORD, kn_id=other, method="review_decision")
    unlink = Unlink(record=RECORD, kn_id=other)
    split = (*_linked(), _mint(B), _mint(C), _mint(other), *SPLIT)
    merge = Merge(kn_id=B, survivor=other)
    assert _claim_owner(*split, link, unlink, merge) is None
    assert _claim_owner(*split, merge, link, unlink) == other
