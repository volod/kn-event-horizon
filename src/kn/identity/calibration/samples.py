"""Load calibration samples from JSON Lines or from the identity journal.

Identifier events name the object, not the record that stated them, so a record shares the
authoritative identifiers of its object. A scored match decides a link from the very scores under
calibration, and its record can bring its own identifiers to the object. An object that ever held a
scored link therefore gives no record any ground-truth identifier.
"""

import json
from pathlib import Path

from kn.identity.calibration.model import Sample, parse_instant
from kn.identity.journal import Journal
from kn.identity.matching.observe import Key
from kn.identity.model import Attribute, Identifier, Link, SourceKey
from kn.identity.state import State

SCORED_MATCH = "scored_match"


def load_samples(path: Path) -> tuple[Sample, ...]:
    rows: list[Sample] = []
    for number, line in enumerate(path.read_text(encoding="ascii").splitlines(), 1):
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as error:
            raise ValueError(f"{path}:{number}: sample is not JSON") from error
        if not isinstance(payload, dict):
            raise ValueError(f"{path}:{number}: sample must be an object")
        rows.append(_sample(payload, f"{path}:{number}"))
    return tuple(rows)


def samples_from_journal(journal: Journal) -> tuple[Sample, ...]:
    return samples_from_state(journal.state())


def samples_from_state(state: State) -> tuple[Sample, ...]:
    rows: list[Sample] = []
    scored = _scored_owners(state)
    for record in state.records.values():
        holding = state.record_link(record)
        if holding is None:
            continue
        versions = [state.versions[key] for key in state.record_versions.get(record.record_id, ())]
        if not versions:
            continue
        # Versions observed together keep their journal order: the last one is the latest.
        latest = max(reversed(versions), key=lambda item: item.observed_at)
        owner = state.resolve(holding.kn_id)[0]
        attributes, identifiers = _holdings(state, owner, record)
        if owner in scored:
            identifiers = ()
        stated = {item.entity_class for item in state.classes.stated(record, owner)}
        rows.extend(
            Sample(
                entity_class=entity_class,
                record=record,
                version=latest.version,
                observed_at=latest.observed_at,
                attributes=attributes,
                authoritative=identifiers,
            )
            for entity_class in sorted(stated)
        )
    return tuple(rows)


def _scored_owners(state: State) -> frozenset[str]:
    """Objects that hold, or held before a merge or unlink, a link decided by a scored match."""
    owners: set[str] = set()
    for holding in state.holdings.values():
        payload = holding.event.payload
        if isinstance(payload, Link) and payload.method == SCORED_MATCH:
            owners.update(state.resolve(holding.kn_id))
    return frozenset(owners)


def _holdings(
    state: State, owner: str, record: SourceKey
) -> tuple[dict[str, str], tuple[Key, ...]]:
    attributes: dict[str, str] = {}
    identifiers: list[Key] = []
    for holding in state.owned(owner).values():
        payload = holding.event.payload
        if isinstance(payload, Attribute) and payload.record in {None, record}:
            attributes[payload.field_id] = payload.original
        if isinstance(payload, Identifier) and payload.authority == "authoritative":
            identifiers.append(
                Key(namespace=payload.namespace, issuer=payload.issuer, value=payload.value)
            )
    unique = tuple(dict.fromkeys(identifiers))
    return attributes, unique


def _sample(payload: dict[str, object], where: str) -> Sample:
    try:
        record = payload["record"]
        if not isinstance(record, dict):
            raise ValueError("record")
        attributes = payload.get("attributes", {})
        if not isinstance(attributes, dict):
            raise ValueError("attributes")
        keys = payload.get("authoritative", ())
        if not isinstance(keys, list):
            raise ValueError("authoritative")
        observed = payload["observed_at"]
        if not isinstance(observed, str):
            raise ValueError("observed_at")
        return Sample(
            entity_class=str(payload["entity_class"]),
            record=SourceKey(source=str(record["source"]), key=str(record["key"])),
            version=str(payload["version"]),
            observed_at=parse_instant(observed),
            attributes={str(field): str(value) for field, value in attributes.items()},
            authoritative=tuple(Key.model_validate(item) for item in keys),
            same_as=_optional(payload.get("same_as")),
            distinct_from=_optional(payload.get("distinct_from")),
        )
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"{where}: invalid calibration sample") from error


def _optional(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value:
        raise ValueError("label")
    return value
