"""Emit ODCS tables, identity traits and field properties for the space contract."""

from typing import Any

from kn.contracts.key_roles import stored_type
from kn.domains.space.keys import identity
from kn.domains.space.model import Field, Table
from kn.domains.space.schema import field_id
from kn.domains.space.vocab import IDENTITY_WEAK

# WGS 84 longitude and latitude.
SRID = 4326
PRIORITY = {
    "mode": "priority",
    "priorityCriteria": ["source_rank", "evidence_class", "data_time"],
    "minimumSourceRank": "third_party",
    "minimumEvidenceClass": "secondary",
    "timeBasis": "published",
    "valueTolerance": 0,
    "freshnessSeconds": 0,
    "emptyValueHandling": "review",
}
LATEST = {**PRIORITY, "mode": "latest_observed", "timeBasis": "observed", "freshnessSeconds": 86400}
ACCUMULATE = {**PRIORITY, "mode": "accumulate"}
FIXED = {**PRIORITY, "mode": "fixed"}
POLICIES = {
    "priority": PRIORITY,
    "latest_observed": LATEST,
    "accumulate": ACCUMULATE,
    "fixed": FIXED,
}


def table_document(table: Table) -> dict[str, Any]:
    properties = [_property(table, field) for field in table.fields]
    custom: list[dict[str, Any]] = [
        {
            "property": "kn.humanVerification",
            "value": {
                "strategy": "external",
                "resolver": "contract-v1",
                "recordFields": [field_id(table.name, field.name) for field in table.fields],
                "fieldContexts": {},
                "defaultFieldContext": "record",
            },
        }
    ]
    if table.entity_class:
        custom.append({"property": "kn.entityClass", "value": table.entity_class})
    if table.match_profile:
        custom.append({"property": "kn.identity", "value": _identity(table)})
    if table.kind in {"object", "set"}:
        custom.extend(_projection_traits())
    if table.kind == "observation":
        custom.extend(_observation_traits(table))
    if table.presence:
        custom.append(
            {
                "property": "kn.presence",
                "value": [
                    {"name": name, "rule": rule, "fields": list(fields)}
                    for name, rule, fields in table.presence
                ],
            }
        )
    indexes = [*table.indexes, *_record_index(table)]
    if indexes:
        custom.append(
            {
                "property": "kn.index",
                "value": [
                    {"name": name, "fields": list(fields), "method": "btree", "unique": False}
                    for name, fields in indexes
                ],
            }
        )
    return {
        "name": table.name,
        "logicalType": "object",
        "physicalType": "table",
        "description": table.description,
        "properties": properties,
        "customProperties": custom,
    }


def _record_index(table: Table) -> list[tuple[str, tuple[str, ...]]]:
    """The writer finds the stored readings of a source record by its versions."""
    if table.kind != "observation":
        return []
    return [(f"{table.name}_version_idx", ("source_version_id",))]


def _projection_traits() -> list[dict[str, Any]]:
    return [
        {
            "property": "kn.temporalProfile",
            "value": {
                "recordedTime": "projected_at",
                "asOf": "knowledge_time",
                "nullSemantics": "unknown",
            },
        },
        {
            "property": "kn.lineageRefs",
            "value": [
                {
                    "dataset": "kn.core.evidence.canonical_facts",
                    "mapping": "space.canonical-projection-v1",
                }
            ],
        },
    ]


def _observation_traits(table: Table) -> list[dict[str, Any]]:
    traits: list[dict[str, Any]] = [
        {
            "property": "kn.temporalProfile",
            "value": {
                "observedTime": "observed_at",
                "recordedTime": "recorded_at",
                "asOf": "bitemporal",
                "nullSemantics": "unknown",
            },
        },
        {
            "property": "kn.evidence",
            "value": {
                "required": True,
                "assertionField": "assertion_type",
                "minimumClass": "secondary",
                "referenceFields": ["evidence_id", "source_version_id", "observed_at"],
            },
        },
    ]
    lineage = _derived_lineage(table.name)
    if lineage:
        traits.append({"property": "kn.lineageRefs", "value": lineage})
    return traits


def _derived_lineage(table: str) -> list[dict[str, str]]:
    if table == "visibility_statistic":
        return [{"dataset": "kn.space.model", "mapping": "space.visibility-geometry-v1"}]
    if table == "system_band_assignment":
        return [{"dataset": "kn.space.model", "mapping": "space.ieee-band-v1"}]
    return []


def _identity(table: Table) -> dict[str, Any]:
    attributes = []
    for name in table.identity_fields:
        field = next(item for item in table.fields if item.name == name)
        weak = name in IDENTITY_WEAK
        attributes.append(
            {
                "fieldId": field_id(table.name, field.name),
                "normalizer": "legal-name-v1" if weak else "upper-identifier-v1",
                "comparator": "graded_string" if weak else "normalized_exact",
                "authority": "weak" if weak else "source_qualified",
            }
        )
    return {
        "strategy": "uuidv7",
        "externalKeys": [{"namespace": "kn", "fields": ["kn_id"], "authority": "authoritative"}],
        "sourceRecordKey": ["kn_id"],
        "attributes": attributes,
        "matchProfile": table.match_profile,
    }


def _property(table: Table, field: Field) -> dict[str, Any]:
    custom: list[dict[str, Any]] = [
        {"property": "kn.fieldId", "value": field_id(table.name, field.name)}
    ]
    key = identity(table, field)
    stored = stored_type(key["role"]) if key else None
    if key:
        custom.append({"property": "kn.key", "value": key})
    if field.policy:
        custom.insert(0, {"property": "kn.updatePolicy", "value": POLICIES[field.policy]})
    if field.enum:
        custom.append({"property": "kn.enum", "value": list(field.enum)})
    if field.unit:
        original, normalized, quantity, rule = field.unit
        custom.append(
            {
                "property": "kn.units",
                "value": {
                    "originalUnit": original,
                    "normalizedUnit": normalized,
                    "quantityType": quantity,
                    "conversionRule": rule,
                },
            }
        )
    if field.spatial:
        custom.append(
            {
                "property": "kn.spatialProfile",
                "value": {
                    "geometryType": field.spatial,
                    "srid": SRID,
                    "precision": 6,
                    "coverageSemantics": "space.reported_geometry",
                    "validity": "allow_empty",
                },
            }
        )
    if field.partial_date:
        custom.append({"property": "kn.partialDate", "value": True})
    return {
        "name": field.name,
        "logicalType": field.logical,
        **({"physicalType": stored} if stored else {}),
        "required": field.required,
        "primaryKey": field.pk,
        "customProperties": custom,
        "description": field.description,
    }
