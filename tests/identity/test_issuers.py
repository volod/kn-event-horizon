"""A public identifier is one whoever states it. A private value belongs to its issuer."""

from datetime import timedelta

import pytest

from kn.identity.calibration.model import Sample
from kn.identity.calibration.pairs import components
from kn.identity.events import event
from kn.identity.matching.observe import Key
from kn.identity.matching.resolve import resolve
from kn.identity.model import Identifier, Merge, SourceKey
from kn.identity.state import State, replay
from kn.interchange.import_issuers import identifier_issuers, shared_private_values
from tests.identity.test_matching import NOW, A, B, append, observation, profile, registry

PUBLIC, PRIVATE = "lei", "vendor_account"


def _held(kn_id: str, namespace: str, issuer: str) -> Identifier:
    return Identifier(
        kn_id=kn_id,
        namespace=namespace,
        issuer=issuer,
        value="42",
        authority="authoritative",
        valid_from=NOW - timedelta(days=1),
    )


def _state(*payloads: Identifier | Merge) -> State:
    events = tuple(registry(profile(), [{"attributes": {}}, {"attributes": {}}]).events)
    for payload in payloads:
        events = append(events, payload)
    return replay(events)


def _resolved(state: State, namespace: str, issuer: str) -> tuple[str, str | None]:
    key = Key(namespace=namespace, issuer=issuer, value="42")
    incoming = observation({}).model_copy(update={"authoritative": (key,)})
    match = resolve(state, profile(), incoming)
    return match.decision, match.selected


def _record(kn_id: str, namespace: str) -> dict[str, object]:
    key = {"authority": "authoritative", "namespace": namespace, "native_id": "42"}
    return {"kn_id": kn_id, "identifiers": [key]}


def test_each_issuer_of_a_private_value_has_its_own_object() -> None:
    state = _state(_held(A, PRIVATE, "one"), _held(B, PRIVATE, "two"))
    assert _resolved(state, PRIVATE, "one") == ("link", A)
    assert _resolved(state, PRIVATE, "two") == ("link", B)
    assert _resolved(state, PRIVATE, "three") == ("mint", None)


@pytest.mark.parametrize(("namespace", "issuer"), [(PUBLIC, "two"), (PRIVATE, "one")])
def test_one_identifier_has_one_holder_at_a_time(namespace: str, issuer: str) -> None:
    with pytest.raises(ValueError, match="validity overlaps"):
        _state(_held(A, namespace, "one"), _held(B, namespace, issuer))


def test_a_merge_proof_follows_the_same_rule() -> None:
    def merged(namespace: str) -> State:
        held = _state(_held(A, namespace, "one")).events
        proven = event(
            Merge(kn_id=B, survivor=A, authoritative=_held(B, namespace, "two")),
            previous=held[-1],
            occurred_at=NOW,
            actor="engine:fixture",
            reason="Exact authoritative identity",
            evidence="archive:observation",
        )
        return replay((*held, proven))

    assert merged(PUBLIC).resolve(B) == (A,)
    with pytest.raises(ValueError, match="shared current authoritative identifier"):
        merged(PRIVATE)


@pytest.mark.parametrize(("namespace", "groups"), [(PUBLIC, 1), (PRIVATE, 2)])
def test_calibration_pairs_follow_the_same_rule(namespace: str, groups: int) -> None:
    samples = tuple(
        Sample(
            record=SourceKey(source=issuer, key="1"),
            entity_class="core.organization",
            version="1",
            observed_at=NOW,
            attributes={},
            authoritative=(Key(namespace=namespace, issuer=issuer, value="42"),),
        )
        for issuer in ("one", "two")
    )
    assert len(set(components(samples).values())) == groups


def test_an_own_private_value_keeps_the_issuer_of_its_object_after_merges() -> None:
    key = (PRIVATE, "42")
    held = _held(A, PRIVATE, "one"), _held(B, PRIVATE, "two")

    def issuer(state: State, kn_id: str, *, same: bool = True) -> str:
        return identifier_issuers(state, [_record(kn_id, PRIVATE)], "host", same=same)[key]

    for state in (_state(*held), _state(*held, Merge(kn_id=A, survivor=B))):
        assert (issuer(state, A), issuer(state, B)) == ("one", "two")
        assert issuer(state, A, same=False) == "host"
    moved = _state(held[0], Merge(kn_id=A, survivor=B))
    assert issuer(moved, B) == "one"
    assert issuer(_state(held[0]), B) == "host"


def test_only_a_private_value_of_two_issuers_and_objects_is_ambiguous() -> None:
    def shared(*rows: tuple[str, str, str]) -> bool:
        names = ("namespace", "issuer", "kn_id")
        found = shared_private_values(
            {"value": "42", **dict(zip(names, row, strict=True))} for row in rows
        )
        assert found <= {(rows[0][0], "42")}
        return bool(found)

    assert shared((PRIVATE, "one", A), (PRIVATE, "two", B))
    # The objects were merged, or one issuer gave the value to another object later.
    assert not shared((PRIVATE, "one", A), (PRIVATE, "two", A))
    assert not shared((PRIVATE, "one", A), (PRIVATE, "one", B))
    assert not shared((PUBLIC, "one", A), (PUBLIC, "two", B))
