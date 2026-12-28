"""The issuer of each identifier in a package. The contract does not carry it.

The answer is part of the identity request, so a repeated import and a replay have to find the one of
the first import, also when other sources registered the same value since then.
"""

from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping
from typing import Any

from kn.identity.issuers import PUBLIC_ISSUERS
from kn.identity.model import Identifier
from kn.identity.state import State
from kn.interchange.import_model import IdentifierKey


def identifier_issuers(
    state: State, records: Iterable[dict[str, Any]], producer: str, *, same: bool
) -> dict[IdentifierKey, str]:
    """The issuer under which this package states each of its authoritative identifiers."""
    stating: dict[IdentifierKey, set[str]] = defaultdict(set)
    for record in records:
        for item in record.get("identifiers", ()):
            if item["authority"] == "authoritative":
                stating[str(item["namespace"]), str(item["native_id"])].add(str(record["kn_id"]))
    return {
        key: _public(state, key, producer, same=same)
        if key[0] in PUBLIC_ISSUERS
        else _private(state, key, producer, objects if same else set())
        for key, objects in stating.items()
    }


def _public(state: State, key: IdentifierKey, producer: str, *, same: bool) -> str:
    """The authority, or the issuer that an import from before this rule recorded.

    That one was the producer, or for an own package the first issuer registered here.
    """
    first = next(_registered(state, key), None)
    if first is not None and (same or first.issuer == producer):
        return first.issuer
    return PUBLIC_ISSUERS[key[0]]


def _private(state: State, key: IdentifierKey, producer: str, objects: set[str]) -> str:
    """The issuer under which one of these own objects holds the value, or the producer.

    Another source can have brought an own object and its identifier. The object that first held the
    value decides before one that it was merged into, because a merge can follow the import.
    """
    held = list(_registered(state, key))
    direct = [item.issuer for item in held if item.kn_id in objects]
    merged = [item.issuer for item in held if objects & later_objects(state, item.kn_id)]
    return next(iter([*direct, *merged]), producer)


def _registered(state: State, key: IdentifierKey) -> Iterator[Identifier]:
    for holding in state.identifiers(*key):
        if isinstance(payload := holding.event.payload, Identifier):
            yield payload


def later_objects(state: State, kn_id: str) -> set[str]:
    """Every object that an object became, one step after another."""
    found: set[str] = set()
    pending = [kn_id]
    while pending:
        following = set(state.objects[pending.pop()].successors) - found
        found |= following
        pending.extend(following)
    return found


def shared_private_values(
    identifiers: Iterable[Mapping[str, Any]],
) -> frozenset[IdentifierKey]:
    """The private values that different objects hold here, each one from an issuer of its own.

    An export cannot name the issuers, so its reader would take the value for one identifier.
    """
    owners: dict[IdentifierKey, set[str]] = defaultdict(set)
    issuers: dict[IdentifierKey, set[str]] = defaultdict(set)
    for row in identifiers:
        if row["namespace"] not in PUBLIC_ISSUERS:
            key = str(row["namespace"]), str(row["value"])
            owners[key].add(str(row["kn_id"]))
            issuers[key].add(str(row["issuer"]))
    return frozenset(key for key in owners if len(owners[key]) > 1 and len(issuers[key]) > 1)
