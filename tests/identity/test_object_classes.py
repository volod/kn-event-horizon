"""One object has every class that its records state, whatever order they arrive in."""

from itertools import permutations
from pathlib import Path

import pytest

from kn.identity import disjoint
from kn.identity.events import Event
from kn.identity.journal import Journal
from kn.identity.matching.ingest import Receipt, record
from kn.identity.matching.resolve import resolve
from kn.identity.model import (
    Assignment,
    ClassStated,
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
)
from kn.identity.state import State, replay
from tests.identity.fixtures import LEI, A, B, C
from tests.identity.test_matching import observation, profile
from tests.identity.test_state import append

ORGANIZATION, FAMILY, MODEL = "core.organization", "core.product_family", "core.product_model"
CLASSES = (ORGANIZATION, FAMILY, MODEL)
NAME = {"organization.name": "Example Instruments"}


@pytest.fixture(autouse=True)
def pairs(monkeypatch: pytest.MonkeyPatch) -> set[frozenset[str]]:
    """The declared disjoint pairs, none unless a test adds one."""
    declared: set[frozenset[str]] = set()
    monkeypatch.setattr(disjoint, "disjoint_pairs", lambda: declared)
    return declared


def _state(*payloads: Payload) -> State:
    events: tuple[Event, ...] = ()
    for payload in payloads:
        events = append(events, payload)
    return replay(events)


def _key(number: object) -> SourceKey:
    return SourceKey(source="fixture:known", key=str(number))


def _object(kn_id: str, *classes: str) -> tuple[Payload, ...]:
    """An object with one linked record for each class."""
    first, *others = classes
    found: list[Payload] = [
        Mint(kn_id=kn_id, entity_class=first, anchor=_key(kn_id + first)),
        Link(record=_key(kn_id + first), kn_id=kn_id, method="existing_link"),
    ]
    for item in others:
        key = _key(kn_id + item)
        found += [
            Link(record=key, kn_id=kn_id, method="existing_link"),
            ClassStated(kn_id=kn_id, entity_class=item, record=key),
        ]
    return tuple(found)


def _record(journal: Journal, entity_class: str, *, version: str = "1", **given: object) -> Receipt:
    incoming = observation(
        NAME if entity_class == ORGANIZATION else {},
        lei=LEI,
        source="fixture:" + entity_class.replace(".", "_"),
        version=version,
    ).model_copy(update=given)
    with journal.locked() as locked:
        return record(
            locked, profile(entity_class), incoming, actor="engine:test", evidence="archive:test"
        )


@pytest.mark.parametrize("order", list(permutations(CLASSES)))
def test_records_of_three_classes_share_one_object_in_every_order(
    tmp_path: Path, order: tuple[str, ...]
) -> None:
    journal = Journal(tmp_path)
    receipts = [_record(journal, item) for item in order]
    assert [item.match.decision for item in receipts] == ["mint", "link", "link"]
    (kn_id,) = {item.kn_id for item in receipts}
    assert kn_id is not None
    state = journal.state()
    assert state.classes.of(kn_id) == tuple(sorted(CLASSES))
    stated = {
        (item.entity_class, item.record.source if item.record else None)
        for item in state.classes.statements.values()
    }
    assert stated == {(item, "fixture:" + item.replace(".", "_")) for item in CLASSES}
    before = journal.path.read_bytes()
    for item in order:
        _record(journal, item)
    assert journal.path.read_bytes() == before, "a repeated delivery adds nothing"
    _record(journal, order[0], version="2")
    assert journal.state().classes.statements.keys() == state.classes.statements.keys()


def test_a_record_that_states_an_ended_class_gives_it_again(tmp_path: Path) -> None:
    journal = Journal(tmp_path)
    kn_id = _record(journal, ORGANIZATION).kn_id
    assert kn_id is not None
    _reviewed(journal, Reclassify(kn_id=kn_id, added=FAMILY, ended=ORGANIZATION))
    assert journal.state().classes.of(kn_id) == (FAMILY,)
    _record(journal, ORGANIZATION)
    assert journal.state().classes.of(kn_id) == (FAMILY,), "the same delivery states nothing new"
    later = _record(journal, ORGANIZATION, version="2")
    assert (later.match.decision, later.kn_id) == ("link", kn_id)
    state = journal.state()
    assert state.classes.of(kn_id) == (ORGANIZATION, FAMILY)
    assert sum(item.ended is None for item in state.classes.statements.values()) == 2


def _reviewed(journal: Journal, payload: Payload) -> None:
    with journal.locked() as locked:
        locked.append(append(locked.events, payload)[-1])


def test_a_stopped_class_statement_is_completed_by_the_retry(tmp_path: Path) -> None:
    journal = Journal(tmp_path)
    _record(journal, ORGANIZATION)
    _record(journal, FAMILY)
    lines = journal.path.read_bytes().splitlines(keepends=True)
    kinds = [event.payload.kind for event in journal.read()]
    cut = kinds.index("class_stated")
    journal.path.write_bytes(b"".join(lines[:cut]))
    stopped = Journal(tmp_path)
    assert stopped.state().pending_match() is not None
    _record(stopped, FAMILY)
    assert stopped.path.read_bytes() == b"".join(lines)


def test_a_record_with_a_shared_identifier_of_a_disjoint_class_goes_to_review(
    tmp_path: Path, pairs: set[frozenset[str]]
) -> None:
    journal = Journal(tmp_path)
    kn_id = _record(journal, ORGANIZATION).kn_id
    pairs.add(frozenset({FAMILY, ORGANIZATION}))
    match = _record(journal, FAMILY).match
    assert (match.decision, match.trace.route) == ("review", "conflict")
    assert [item.kn_id for item in match.candidates] == [kn_id]
    assert _record(journal, MODEL).match.decision == "link"


def test_a_linked_record_that_changes_to_a_disjoint_class_goes_to_review(
    pairs: set[frozenset[str]],
) -> None:
    pairs.add(frozenset({FAMILY, ORGANIZATION}))
    known = observation(NAME)
    link = Link(record=known.record, kn_id=A, method="existing_link")
    state = _state(Mint(kn_id=A, entity_class=FAMILY, anchor=known.record), link)
    match = resolve(state, profile(), known)
    assert (match.decision, match.trace.route) == ("review", "conflict")


def test_a_merge_gives_the_survivor_the_classes_of_both_once() -> None:
    known = (*_object(A, ORGANIZATION, FAMILY), *_object(B, ORGANIZATION, MODEL))
    state = _state(*known, Merge(kn_id=A, survivor=B))
    assert state.classes.of(B) == tuple(sorted(CLASSES))
    assert state.classes.of(A) == (ORGANIZATION, FAMILY), "the merged object shows what it was"
    assert not state.classes.has(A, FAMILY)
    records = [item.record for item in state.classes.held(B)]
    assert len(records) == len(set(records)) == 4


def test_a_merge_keeps_one_statement_of_a_record_that_changed_its_object() -> None:
    """An object keeps its last class when a record leaves, so both can have one of that record."""
    record = _key(A + ORGANIZATION)
    moved = (
        Unlink(record=record, kn_id=A),
        Link(record=record, kn_id=B, method="existing_link"),
        ClassStated(kn_id=B, entity_class=ORGANIZATION, record=record),
    )
    known = (*_object(A, ORGANIZATION), *_object(B, FAMILY), *moved)
    state = _state(*known, Merge(kn_id=A, survivor=B))
    assert [item.record for item in state.classes.held(B)].count(record) == 1


def test_a_split_that_joins_disjoint_classes_is_refused(pairs: set[frozenset[str]]) -> None:
    pairs.add(frozenset({FAMILY, ORGANIZATION}))
    state = _state(*_object(A, FAMILY), *_object(B, ORGANIZATION), *_object(C, MODEL))
    (link,) = state.owned(A)
    for successor in (B, C):
        given = (Assignment(item_id=link, successor=successor),)
        split = Split(kn_id=A, successors=(B, C), assignments=given)
        if successor == C:
            disjoint.require_compatible(state, split)
        else:
            with pytest.raises(ValueError, match="disjoint classes"):
                disjoint.require_compatible(state, split)


def test_a_split_gives_each_successor_the_classes_of_its_links() -> None:
    known = (
        *_object(A, ORGANIZATION, FAMILY, MODEL),
        *_object(B, ORGANIZATION),
        *_object(C, MODEL),
    )
    events: tuple[Event, ...] = ()
    for payload in known:
        events = append(events, payload)
    state = replay(events)
    goes = {ORGANIZATION: B, FAMILY: B, MODEL: C}
    assignments = tuple(
        {
            "item_id": key,
            "successor": next(
                goes[item] for item in goes if holding.event.payload.record.key == A + item
            ),  # type: ignore[union-attr]
        }
        for key, holding in state.owned(A).items()
    )
    split = Split.model_validate({"kn_id": A, "successors": (B, C), "assignments": assignments})
    state = replay(append(events, split))
    assert state.classes.of(B) == (ORGANIZATION, FAMILY)
    assert state.classes.of(C) == (MODEL,)
    assert state.classes.of(A) == tuple(sorted(CLASSES))


def test_a_retired_and_restored_object_keeps_its_classes() -> None:
    known = _object(A, ORGANIZATION, FAMILY)
    assert _state(*known, Retire(kn_id=A)).classes.of(A) == (ORGANIZATION, FAMILY)
    state = _state(*known, Retire(kn_id=A), Restore(kn_id=A))
    assert state.classes.of(A) == (ORGANIZATION, FAMILY)


def test_an_unlinked_record_takes_its_class_along_except_the_last_one() -> None:
    known = _object(A, ORGANIZATION, FAMILY)
    family = Unlink(record=_key(A + FAMILY), kn_id=A)
    state = _state(*known, family)
    assert state.classes.of(A) == (ORGANIZATION,)
    state = _state(*known, family, Unlink(record=_key(A + ORGANIZATION), kn_id=A))
    assert state.classes.of(A) == (ORGANIZATION,)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"ended": MODEL}, "does not have"),
        ({"added": FAMILY}, "already has"),
        ({"ended": FAMILY, "added": FAMILY}, "different classes"),
        ({}, "adds a class, ends one"),
    ],
)
def test_a_reclassification_without_an_effect_is_refused(
    change: dict[str, str], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        _state(*_object(A, ORGANIZATION, FAMILY), Reclassify(kn_id=A, **change))


def test_a_reclassification_never_ends_the_last_class() -> None:
    with pytest.raises(ValueError, match="last class"):
        _state(*_object(A, ORGANIZATION), Reclassify(kn_id=A, ended=ORGANIZATION))


def test_a_scored_match_compares_only_objects_of_the_class(tmp_path: Path) -> None:
    journal = Journal(tmp_path)
    kn_id = _record(journal, ORGANIZATION).kn_id
    assert kn_id is not None
    incoming = observation(NAME, source="fixture:other")
    assert resolve(journal.state(), profile(), incoming).candidates != ()
    _reviewed(journal, Reclassify(kn_id=kn_id, added=FAMILY, ended=ORGANIZATION))
    match = resolve(journal.state(), profile(), incoming)
    assert (match.decision, match.candidates) == ("mint", ())
