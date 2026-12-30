"""Turn a KN snapshot into the field values an export may send.

A value the audience may not receive is counted and dropped. It is never copied into a plan.
"""

from collections import defaultdict
from dataclasses import dataclass

from kn.evidence.ranking import Audience
from kn.interchange.export.model import (
    ObjectSnapshot,
    ObservationSnapshot,
    Reading,
    Snapshot,
)
from kn.interchange.export.ties import CONDITION_SETS, DISPUTED, one_per_field
from kn.interchange.inventree.export.model import METADATA, Undecided
from kn.interchange.inventree.mapping import FieldMapping, ResourceMapping
from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.ledger.keys import value_text
from kn.interchange.ledger.model import FieldOwner
from kn.interchange.ledger.series import observation_series

NATIVE = "native"
PARAMETER = "parameter"
_SERIES = "series"


@dataclass(frozen=True, slots=True)
class Candidate:
    """One permitted value, already placed on the resource that will hold it."""

    resource: str
    class_id: str
    kn_id: str
    series: str
    field_id: str
    native: str
    value: object
    scale: int | None
    carrier: str
    rights: str
    source_id: str | None
    subject_resource: str
    subject_kn_id: str
    claim: str | None


def collect(
    snapshot: Snapshot,
    adapter: InventreeProfile,
    owners: tuple[FieldOwner, ...],
    audience: Audience,
) -> tuple[tuple[Candidate, ...], int]:
    """Permitted candidates in a stable order, and how many readings rights excluded."""
    owned = {(row.resource, row.field_id): row.owner for row in owners}
    found: list[Candidate] = []
    excluded = 0
    for resource in adapter.resources:
        if resource.class_id is None:
            continue
        excluded += _resource(snapshot, resource, adapter, owned, audience, found)
    found.sort(key=_order)
    return tuple(found), excluded


def undecided(snapshot: Snapshot, adapter: InventreeProfile) -> tuple[Undecided, ...]:
    """The mapped fields that the plan leaves out because no rule decides their value."""
    fields: dict[str, set[str]] = defaultdict(set)
    for resource in adapter.resources:
        if resource.class_id is not None:
            native = {mapping.field_id for mapping in resource.fields}
            fields[resource.class_id] |= native | {*resource.metadata, *resource.parameters}
    found = {
        Undecided(item.class_id, item.kn_id, reading.field_id, CONDITION_SETS)
        for item in snapshot.objects
        for reading in one_per_field(item.readings)[1]
        if reading.field_id in fields[item.class_id]
    }
    found |= {
        Undecided(loss.class_id or "", loss.kn_id or "", loss.field_id or "", loss.reason)
        for loss in snapshot.omissions
        if loss.reason == DISPUTED and loss.field_id in fields[loss.class_id or ""]
    }
    return tuple(sorted(found, key=lambda item: (item.class_id, item.kn_id, item.field_id)))


def _resource(
    snapshot: Snapshot,
    resource: ResourceMapping,
    adapter: InventreeProfile,
    owned: dict[tuple[str, str], str],
    audience: Audience,
    found: list[Candidate],
) -> int:
    excluded = 0
    for item in snapshot.objects:
        if item.class_id != resource.class_id:
            continue
        excluded += _object_fields(item, resource, owned, audience, found)
    subjects = _subjects(resource, adapter)
    for observation in snapshot.observations:
        if observation.class_id != resource.class_id:
            continue
        subject = subjects.get(observation.subject_class, "")
        excluded += _observation_fields(observation, resource, owned, audience, found, subject)
    return excluded


def _subjects(resource: ResourceMapping, adapter: InventreeProfile) -> dict[str, str]:
    """Prefer the specific manufacturer part over the internal part it may also bind."""
    subject = resource.subject
    if subject is None:
        return {}
    owners = [owner for owner in adapter.resources if owner.resource in subject.resources]
    return {
        class_id: owner.resource
        for owner in sorted(owners, key=lambda item: len(item.classes), reverse=True)
        for class_id in owner.classes
    }


def _object_fields(
    item: ObjectSnapshot,
    resource: ResourceMapping,
    owned: dict[tuple[str, str], str],
    audience: Audience,
    found: list[Candidate],
) -> int:
    readings = {reading.field_id: reading for reading in one_per_field(item.readings)[0]}
    excluded = _mapped(item.kn_id, "", resource, readings, owned, audience, found, NATIVE)
    excluded += _carried(
        item.kn_id, resource, resource.metadata, readings, owned, audience, found, METADATA
    )
    return excluded + _parameters(item, resource, readings, owned, audience, found)


def _observation_fields(
    item: ObservationSnapshot,
    resource: ResourceMapping,
    owned: dict[tuple[str, str], str],
    audience: Audience,
    found: list[Candidate],
    subject_resource: str,
) -> int:
    readings = {reading.field_id: reading for reading in item.readings}
    series = _series(next(iter(readings.values()), None), "")
    return _mapped(
        item.subject_kn_id,
        series,
        resource,
        readings,
        owned,
        audience,
        found,
        NATIVE,
        subject_resource=subject_resource,
    )


def _parameters(
    item: ObjectSnapshot,
    resource: ResourceMapping,
    readings: dict[str, Reading],
    owned: dict[tuple[str, str], str],
    audience: Audience,
    found: list[Candidate],
) -> int:
    """A parameter of this object is its own binding. The template name is the field ID.

    InvenTree keeps the value as text and refuses a JSON boolean, so a number or a flag is sent as
    its JSON text, which the import reads back as the same value.
    """
    excluded = 0
    for field_id in resource.parameters:
        reading = readings.get(field_id)
        if reading is None or not reading.has_value:
            continue
        if not _permitted(reading, audience):
            excluded += 1
            continue
        if owned.get(("parameter", "parameter.raw_value")) != "kn":
            continue
        found.append(
            Candidate(
                "parameter",
                "core.parameter_observation",
                item.kn_id,
                field_id,
                "parameter.raw_value",
                "data",
                reading.value if isinstance(reading.value, str) else value_text(reading.value),
                None,
                PARAMETER,
                _rights(reading),
                reading.source_id,
                resource.resource,
                item.kn_id,
                reading.claim_key,
            )
        )
    return excluded


def _mapped(
    kn_id: str,
    series: str,
    resource: ResourceMapping,
    readings: dict[str, Reading],
    owned: dict[tuple[str, str], str],
    audience: Audience,
    found: list[Candidate],
    carrier: str,
    subject_resource: str = "",
) -> int:
    excluded = 0
    for mapping in resource.fields:
        if owned.get((resource.resource, mapping.field_id)) != "kn":
            continue
        reading = readings.get(mapping.field_id)
        if reading is None or not reading.has_value:
            continue
        if not _permitted(reading, audience):
            excluded += 1
            continue
        value = _round_trip(mapping, reading.value)
        if value is None:
            continue
        found.append(
            _candidate(
                resource,
                kn_id,
                series,
                mapping,
                value,
                carrier,
                reading,
                subject_resource,
            )
        )
    return excluded


def _carried(
    kn_id: str,
    resource: ResourceMapping,
    field_ids: tuple[str, ...],
    readings: dict[str, Reading],
    owned: dict[tuple[str, str], str],
    audience: Audience,
    found: list[Candidate],
    carrier: str,
) -> int:
    excluded = 0
    for field_id in field_ids:
        if owned.get((resource.resource, field_id)) != "kn":
            continue
        reading = readings.get(field_id)
        if reading is None or not reading.has_value:
            continue
        if not _permitted(reading, audience):
            excluded += 1
            continue
        found.append(
            Candidate(
                resource.resource,
                resource.class_id or "",
                kn_id,
                "",
                field_id,
                field_id,
                reading.value,
                None,
                carrier,
                _rights(reading),
                reading.source_id,
                resource.resource,
                kn_id,
                reading.claim_key,
            )
        )
    return excluded


def _candidate(
    resource: ResourceMapping,
    kn_id: str,
    series: str,
    mapping: FieldMapping,
    value: object,
    carrier: str,
    reading: Reading,
    subject_resource: str,
) -> Candidate:
    return Candidate(
        resource.resource,
        resource.class_id or "",
        kn_id,
        series,
        mapping.field_id,
        mapping.native,
        value,
        mapping.scale,
        carrier,
        _rights(reading),
        reading.source_id,
        subject_resource,
        kn_id,
        reading.claim_key,
    )


def _round_trip(mapping: FieldMapping, value: object) -> object | None:
    """A flag reads back as its first enum value. Any other value is a loss, not a write."""
    if not mapping.values:
        return value
    if value == mapping.values[0]:
        return value
    if isinstance(value, list) and mapping.values[0] in value:
        return mapping.values[0]
    return None


def _series(reading: Reading | None, field_id: str) -> str:
    conditions = {} if reading is None or reading.conditions is None else reading.conditions
    if set(conditions) == {_SERIES} and isinstance(conditions[_SERIES], str):
        return str(conditions[_SERIES])
    if conditions:
        return observation_series(conditions)
    return field_id


def _permitted(reading: Reading, audience: Audience) -> bool:
    """The package export rule: a missing token is kept only for an audience with no list."""
    if reading.rights is None:
        return audience.rights is None
    return audience.permits(reading.rights, reading.source_id)


def _rights(reading: Reading) -> str:
    return reading.rights or "owner_private"


def _order(item: Candidate) -> tuple[str, str, str, str]:
    return (item.resource, item.kn_id, item.series, item.field_id)


def attribute_map(item: ObjectSnapshot) -> dict[str, str]:
    """Identity attributes keyed by field ID. Readings are applied by the caller."""
    found: dict[str, str] = {}
    for entry in item.attributes:
        field_id = entry.get("field_id")
        normalized = entry.get("normalized")
        if isinstance(field_id, str) and isinstance(normalized, str):
            found[field_id] = normalized
    return found
