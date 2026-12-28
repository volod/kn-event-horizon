"""The identifiers that an export states for each object, with the proof of each merge.

The registry holds an identifier once, on one object. A merge event carries the observation of the
same identifier on the other object, and the next reader needs both to make that merge.
"""

from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from kn.evidence.lineage import instant
from kn.identity.issuers import PUBLIC_ISSUERS, IdentifierKey
from kn.instants import utc

AUTHORITATIVE = "authoritative"
# A value that proves no identity, because the contract cannot name its issuer.
QUALIFIED = "source_qualified"

type Stated = dict[IdentifierKey, dict[str, Any]]


@dataclass(frozen=True)
class _Proof:
    """One merge that an identifier proved, and the object that both sides are now."""

    key: IdentifierKey
    participants: tuple[str, str]
    survivor: str


def stated_identifiers(
    payloads: Iterable[Mapping[str, Any]],
    rows: Sequence[Mapping[str, Any]],
    successors: Mapping[str, Sequence[str]],
    *,
    as_of: str,
) -> dict[str, Stated]:
    """The identifiers of each object, from the events in journal order and the registry rows.

    An object states what was recorded for its KN ID, also after a merge. One without a record of its
    own states what it holds now. `rows` are in journal order too, so the last of one key is current.
    """
    at = utc(as_of)
    recorded: dict[str, Stated] = defaultdict(dict)
    observed: dict[str, Stated] = defaultdict(dict)
    proofs: list[_Proof] = []
    for payload in payloads:
        if payload.get("kind") == "identifier_recorded":
            _state(recorded, payload)
        elif payload.get("kind") == "merged" and payload.get("authoritative") is not None:
            key = _state(observed, payload["authoritative"])
            source = str(payload["kn_id"])
            # A split of the survivor leaves no single object that the merge could name.
            if len(targets := successors.get(source, ())) == 1:
                proofs.append(_Proof(key, (source, str(payload["survivor"])), str(targets[0])))
    held: dict[str, Stated] = defaultdict(dict)
    for row in rows:
        _state(held, row)
    found = defaultdict(dict, {key: dict(items) for key, items in (held | recorded).items()})
    for proof in proofs:
        for kn_id in {*proof.participants, proof.survivor}:
            _prove(found[kn_id], proof.key, (observed[kn_id], held[proof.survivor]), at)
    _qualify(found, shared_private_values(rows), proofs, successors)
    return found


def _state(found: dict[str, Stated], payload: Mapping[str, Any]) -> IdentifierKey:
    key = str(payload["namespace"]), str(payload["value"])
    item = {"authority": str(payload["authority"]), "namespace": key[0], "native_id": key[1]}
    for name in ("valid_from", "valid_to"):
        if payload.get(name) is not None:
            item[name] = instant(utc(payload[name]))
    found[str(payload["kn_id"])][key] = item
    return key


def _prove(stated: Stated, key: IdentifierKey, sources: Iterable[Stated], at: datetime) -> None:
    """State the key as the merge observed it on this object, else as the survivor holds it now.

    A statement of the object itself stays while it is a proof. The interval of the holder is never
    replaced by that of the observation, so an identifier that ended proves nothing anymore.
    """
    if key in stated and _proves(stated[key], at):
        return
    items = [source[key] for source in sources if key in source]
    if items:
        stated[key] = dict(next((item for item in items if _proves(item, at)), items[0]))


def _proves(item: Mapping[str, Any], at: datetime) -> bool:
    start, end = item.get("valid_from"), item.get("valid_to")
    return (
        item["authority"] == AUTHORITATIVE
        and (start is None or utc(start) <= at)
        and (end is None or at < utc(end))
    )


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


def _qualify(
    found: Mapping[str, Stated],
    shared: frozenset[IdentifierKey],
    proofs: Iterable[_Proof],
    successors: Mapping[str, Sequence[str]],
) -> None:
    """State a private value that two issuers gave to two objects as no proof of identity.

    The objects of one proven merge keep it, because they are one object. A value that proves the merges
    of two different objects proves neither: a reader would join all of them.
    """
    proven: dict[IdentifierKey, set[str]] = defaultdict(set)
    for proof in proofs:
        proven[proof.key].add(proof.survivor)
    for kn_id, items in found.items():
        for key in items.keys() & shared:
            if proven[key] != set(_current(kn_id, successors)):
                items[key]["authority"] = QUALIFIED


def _current(kn_id: str, successors: Mapping[str, Sequence[str]]) -> Iterator[str]:
    yield from successors.get(kn_id) or (kn_id,)
