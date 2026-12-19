"""Load calibration samples from JSON Lines or from the identity journal."""

import json
from pathlib import Path

from kn.identity.calibration.model import Sample, parse_instant
from kn.identity.journal import Journal
from kn.identity.matching.observe import Key
from kn.identity.model import Attribute, Identifier, SourceKey
from kn.identity.state import State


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
    for record in state.records.values():
        holding = state.record_link(record)
        if holding is None:
            continue
        versions = [state.versions[key] for key in state.record_versions.get(record.record_id, ())]
        if not versions:
            continue
        latest = max(versions, key=lambda item: (item.observed_at, item.version))
        owner = state.resolve(holding.kn_id)[0]
        attributes, identifiers = _holdings(state, owner, record)
        rows.append(
            Sample(
                entity_class=state.objects[owner].entity_class,
                record=record,
                version=latest.version,
                observed_at=latest.observed_at,
                attributes=attributes,
                authoritative=identifiers,
            )
        )
    return tuple(rows)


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
