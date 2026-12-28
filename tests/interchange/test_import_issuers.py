"""The issuer under which an import states a private identifier of its own object."""

from kn.identity.model import Merge
from kn.identity.state import State
from kn.interchange.import_issuers import identifier_issuers
from tests.identity.test_issuers import PRIVATE, _held, _state
from tests.identity.test_matching import A, B


def _record(kn_id: str, namespace: str) -> dict[str, object]:
    key = {"authority": "authoritative", "namespace": namespace, "native_id": "42"}
    return {"kn_id": kn_id, "identifiers": [key]}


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
