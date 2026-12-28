"""A record whose link has closed resolves by the present state of the object that it belonged to."""

import pytest

from kn.identity.events import Event
from kn.identity.matching.resolve import resolve
from kn.identity.model import (
    Attribute,
    Link,
    Merge,
    Mint,
    Payload,
    Reclassify,
    Restore,
    Retire,
    SourceKey,
    Split,
)
from kn.identity.state import State, replay
from tests.identity.fixtures import A, B, C
from tests.identity.test_matching import observation, profile
from tests.identity.test_state import append

ORGANIZATION, FAMILY = "core.organization", "core.product_family"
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


def _outcome(state: State, **given: object) -> tuple[str, str, str | None]:
    match = resolve(state, CONFIG, observation(NAME, **given))  # type: ignore[arg-type]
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


def test_the_anchor_of_a_reclassified_successor_follows_its_merge() -> None:
    changed = (_mint(A, FAMILY), Reclassify(kn_id=A, successor=_mint(B, anchor=RECORD)))
    assert _outcome(_state(*changed)) == ("link", "existing_link", B)
    merged = (*changed, _mint(C), Merge(kn_id=B, survivor=C))
    assert _outcome(_state(*merged)) == ("link", "existing_link", C)
    assert _outcome(_state(*changed, Retire(kn_id=B)))[:2] == ("left_out", "retired")


def test_a_record_of_a_reclassified_object_is_left_out() -> None:
    state = _state(*_linked(), Reclassify(kn_id=A, successor=_mint(B, FAMILY)))
    assert _outcome(state) == ("left_out", "reclassified", None)


def test_a_record_that_changes_its_own_class_is_still_a_conflict() -> None:
    state = _state(_mint(A, FAMILY), Link(record=RECORD, kn_id=A, method="review_decision"))
    assert _outcome(state)[:2] == ("review", "conflict")


def test_an_alias_of_a_retired_object_never_mints() -> None:
    retired = _state(_mint(A), Retire(kn_id=A))
    assert _outcome(retired, aliases=(A,)) == ("left_out", "retired", None)
    reading = Attribute(
        kn_id=B,
        field_id="organization.name",
        original=NAME["organization.name"],
        normalized="example instruments",
        normalizer="legal-name-v1",
        profile_digest=CONFIG.digest,
        record=SourceKey(source="fixture:known", key=B),
    )
    active = _state(_mint(A), Retire(kn_id=A), _mint(B), reading)
    match = resolve(active, CONFIG, observation(NAME, aliases=(A, B)))
    assert match.decision == "review", "an active object of another alias is still offered"
    assert _outcome(_state(_mint(A)), aliases=())[0] == "mint"
