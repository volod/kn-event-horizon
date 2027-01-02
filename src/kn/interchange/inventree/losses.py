"""The loss report: where InvenTree can hold each interchange supply field.

It is derived from the profile's mappings and covers every field of the interchange catalog, which
is the supply model on the wire. A field that no carrier holds needs a reason in `losses`. A field with
a carrier has one only when some of its values are not sent.
"""

from collections import Counter
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from typing import Any

from kn.interchange.inventree.mapping import FieldMapping, ResourceMapping
from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.model import FieldSpec, InterchangeContract
from kn.semantic.classification import classified_scheme
from kn.semantic.reviewed_concepts import reviewed_concepts

NATIVE = "native"
PARAMETER = "parameter"
METADATA = "metadata"
NOT_REPRESENTABLE = "not_representable"
CLASSIFICATIONS = (NATIVE, PARAMETER, METADATA, NOT_REPRESENTABLE)


@dataclass(frozen=True)
class FieldLoss:
    """One supply field. `written` is false when KN only reads it, so an export loses it."""

    field_id: str
    classification: str
    carriers: tuple[str, ...] = ()
    written: bool = False
    # Known values that the carrier has no place for.
    lost_values: tuple[str, ...] = ()
    reason: str | None = None

    def row(self) -> dict[str, Any]:
        return asdict(self)


def loss_report(profile: InventreeProfile, contract: InterchangeContract) -> tuple[FieldLoss, ...]:
    """Classify every supply field once, in catalog order. Run the profile checks first."""
    reasons = {field_id: item.reason for item in profile.losses for field_id in item.fields}
    return tuple(_classify(profile, spec, reasons) for spec in contract.fields)


def counts(report: tuple[FieldLoss, ...]) -> dict[str, int]:
    """The number of fields in each classification, including empty ones."""
    found = Counter(item.classification for item in report)
    return {name: found[name] for name in CLASSIFICATIONS}


def carried(profile: InventreeProfile) -> Iterator[tuple[str, str, str, bool]]:
    """Each carrier as field ID, classification, `resource.field` name, and whether KN writes it."""
    for resource in profile.resources:
        name = resource.resource
        for item in resource.mappings:
            written = item.owner == "kn" and _writes(resource)
            yield item.field_id, NATIVE, f"{name}.{item.native}", written
            if item.via is not None:
                yield item.via, NATIVE, f"{name}.{item.native}", written
        for kind, fields in ((PARAMETER, resource.parameters), (METADATA, resource.metadata)):
            for field_id in fields:
                yield field_id, kind, f"{name}.{kind}", _writes(resource)


def _writes(resource: ResourceMapping) -> bool:
    return resource.capabilities.create or resource.capabilities.update


def _classify(profile: InventreeProfile, spec: FieldSpec, reasons: dict[str, str]) -> FieldLoss:
    found = [item for item in carried(profile) if item[0] == spec.field_id]
    if not found:
        return FieldLoss(spec.field_id, NOT_REPRESENTABLE, reason=reasons.get(spec.field_id))
    return FieldLoss(
        spec.field_id,
        min((item[1] for item in found), key=CLASSIFICATIONS.index),
        tuple(item[2] for item in found),
        any(item[3] for item in found),
        _lost_values(profile, spec),
        reasons.get(spec.field_id),
    )


def known_values(spec: FieldSpec) -> tuple[str, ...]:
    """The values of an enum, or the reviewed concepts of a scheme. A source can state others."""
    scheme = classified_scheme(spec.field_id)
    return spec.enum if scheme is None else reviewed_concepts(scheme)


def _lost_values(profile: InventreeProfile, spec: FieldSpec) -> tuple[str, ...]:
    """What is left of the known values of a field that flags represent only in part."""
    flags: list[FieldMapping] = [
        item
        for resource in profile.resources
        for item in resource.mappings
        if item.field_id == spec.field_id and item.values
    ]
    held = {value for item in flags for value in item.values}
    return tuple(value for value in known_values(spec) if value not in held) if flags else ()
