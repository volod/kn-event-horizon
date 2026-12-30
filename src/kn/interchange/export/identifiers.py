"""The identifiers that an export states for each object: those recorded for its KN ID."""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from kn.evidence.lineage import instant
from kn.identity.issuers import IdentifierKey
from kn.identity.model import without_kn_ids
from kn.instants import utc
from kn.interchange.model import InterchangeContract
from kn.interchange.validate import valid_identifier

type Stated = dict[IdentifierKey, dict[str, Any]]


def exclusion(item: dict[str, Any], contract: InterchangeContract) -> str | None:
    """Why a stated identifier must stay local. Never include the value in the report."""
    if not valid_identifier(item, contract):
        return "identifier does not match the contract"
    native = item["native_id"]
    if without_kn_ids(native) != native:
        return "identifier contains a KN ID"
    return None


def stated_identifiers(
    payloads: Iterable[Mapping[str, Any]], rows: Sequence[Mapping[str, Any]]
) -> dict[str, Stated]:
    """The identifiers of each object, from the events in journal order and the registry rows.

    An object states what was recorded for its KN ID, also after a merge. One without a record of its
    own states what it holds now. `rows` are in journal order too, so the last of one key is current.
    """
    recorded: dict[str, Stated] = defaultdict(dict)
    for payload in payloads:
        if payload.get("kind") == "identifier_recorded":
            _state(recorded, payload)
    held: dict[str, Stated] = defaultdict(dict)
    for row in rows:
        _state(held, row)
    return {**held, **recorded}


def _state(found: dict[str, Stated], payload: Mapping[str, Any]) -> None:
    key = str(payload["namespace"]), str(payload["value"])
    item = {"authority": str(payload["authority"]), "namespace": key[0], "native_id": key[1]}
    for name in ("valid_from", "valid_to"):
        if payload.get(name) is not None:
            item[name] = instant(utc(payload[name]))
    found[str(payload["kn_id"])][key] = item
