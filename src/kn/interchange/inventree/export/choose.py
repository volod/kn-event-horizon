"""Turn a KN snapshot into the field values an export may send.

A value the audience may not receive is counted and dropped. It is never copied into a plan.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from kn.evidence.ranking import Audience
from kn.interchange.export.evidenced import permitted
from kn.interchange.export.model import (
    ObjectSnapshot,
    ObservationSnapshot,
    Reading,
    Snapshot,
)
from kn.interchange.export.ties import general_readings
from kn.interchange.inventree.export.model import METADATA
from kn.interchange.inventree.mapping import FieldMapping, ResourceMapping
from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.ledger.keys import value_text
from kn.interchange.ledger.model import FieldOwner
from kn.interchange.ledger.series import observation_series

NATIVE = "native"
PARAMETER = "parameter"
_SERIES = "series"

# The readings that stand for each field: one, or each member of a set field.
type _Readings = Mapping[str, tuple[Reading, ...]]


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


def readable(readings: Iterable[Reading], audience: Audience) -> tuple[list[Reading], int]:
    """The values that the audience may read, and how many it may not."""
    valued = [item for item in readings if item.has_value]
    shown = [item for item in valued if permitted(item, audience)]
    return shown, len(valued) - len(shown)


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
    readings = general_readings(item.readings)[0]
    excluded = _mapped(item.kn_id, "", resource, readings, owned, audience, found, NATIVE)
    excluded += _carried(
        item.kn_id, "", resource, readings, owned, audience, found, resource.resource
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
    readings = {reading.field_id: (reading,) for reading in item.readings}
    series = _series(next(iter(item.readings), None), "")
    excluded = _mapped(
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
    return excluded + _carried(
        item.subject_kn_id, series, resource, readings, owned, audience, found, subject_resource
    )


def _parameters(
    item: ObjectSnapshot,
    resource: ResourceMapping,
    readings: _Readings,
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
        values, withheld = readable(readings.get(field_id, ()), audience)
        excluded += withheld
        if not values:
            continue
        reading = values[0]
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
    readings: _Readings,
    owned: dict[tuple[str, str], str],
    audience: Audience,
    found: list[Candidate],
    carrier: str,
    subject_resource: str = "",
) -> int:
    """The native fields. Several flags share one field, and each holds its own member of a set."""
    excluded: dict[str, int] = {}
    for mapping in resource.fields:
        if owned.get((resource.resource, mapping.field_id)) != "kn":
            continue
        values, withheld = readable(readings.get(mapping.field_id, ()), audience)
        excluded[mapping.field_id] = withheld
        reading = next((item for item in values if _fits(mapping, item.value)), None)
        if reading is None:
            continue
        found.append(
            _candidate(
                resource,
                kn_id,
                series,
                mapping,
                carrier,
                reading,
                subject_resource,
            )
        )
    return sum(excluded.values())


def _carried(
    kn_id: str,
    series: str,
    resource: ResourceMapping,
    readings: _Readings,
    owned: dict[tuple[str, str], str],
    audience: Audience,
    found: list[Candidate],
    subject_resource: str,
) -> int:
    """The fields that KN keeps in the metadata of the object or of the observation."""
    excluded = 0
    for field_id in resource.metadata:
        if owned.get((resource.resource, field_id)) != "kn":
            continue
        values, withheld = readable(readings.get(field_id, ()), audience)
        excluded += withheld
        if not values:
            continue
        reading = values[0]
        found.append(
            Candidate(
                resource.resource,
                resource.class_id or "",
                kn_id,
                series,
                field_id,
                field_id,
                reading.value,
                None,
                METADATA,
                _rights(reading),
                reading.source_id,
                subject_resource,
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
        reading.value,
        mapping.scale,
        carrier,
        _rights(reading),
        reading.source_id,
        subject_resource,
        kn_id,
        reading.claim_key,
    )


def _fits(mapping: FieldMapping, value: object) -> bool:
    """A flag reads back as its first enum value. Any other value is a loss, not a write."""
    return not mapping.values or value == mapping.values[0]


def _series(reading: Reading | None, field_id: str) -> str:
    conditions = {} if reading is None or reading.conditions is None else reading.conditions
    if set(conditions) == {_SERIES} and isinstance(conditions[_SERIES], str):
        return str(conditions[_SERIES])
    if conditions:
        return observation_series(conditions)
    return field_id


def _rights(reading: Reading) -> str:
    return reading.rights or "owner_private"


def _order(item: Candidate) -> tuple[str, str, str, str]:
    return (item.resource, item.kn_id, item.series, item.field_id)
