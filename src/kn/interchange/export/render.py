"""Turn selected readings into interchange records. A loss never carries the rejected value."""

from decimal import Decimal
from typing import Any

from kn.contracts.model import decimal_text
from kn.interchange.errors import InterchangeError
from kn.interchange.export.model import (
    ObjectSnapshot,
    ObservationSnapshot,
    Reading,
    RelationSnapshot,
)
from kn.interchange.model import CONTRACT_VERSION, PURPOSES, FieldSpec, InterchangeContract
from kn.interchange.records import record_problems
from kn.interchange.values import provenance_problems, value_problems, verification_problems

_STAMP_KEYS = frozenset(
    {
        "attribution",
        "field_id",
        "human_verification_decision_id",
        "human_verified_at",
        "human_verified_by",
        "purpose",
        "scope",
        "target_version",
    }
)
_REQUIRED_STAMP = (
    "attribution",
    "human_verification_decision_id",
    "human_verified_at",
    "human_verified_by",
    "purpose",
    "scope",
    "target_version",
)
UNKNOWN_FIELD = "field is not in the interchange catalog"
WRONG_CLASS = "field does not belong to this class"
UNKNOWN_CLASS = "class is not in the interchange catalog"
NO_KEY = "the object has no complete identity attributes of this class"
RIGHTS_REASON = "rights do not permit this field"
VERIFICATION_REASON = "verification metadata is not supported"
VALUE_REASON = "value does not match the catalog"
PROVENANCE_REASON = "field has no exportable provenance"


def object_document(
    item: ObjectSnapshot,
    fields: list[dict[str, Any]],
    verification: dict[str, Any] | None,
    contract: InterchangeContract,
) -> dict[str, Any]:
    """One object record. Fields that cannot be carried are already losses."""
    document: dict[str, Any] = {
        "class": item.class_id,
        "classes": [dict(entry) for entry in item.classes],
        "contract_version": CONTRACT_VERSION,
        "fields": fields,
        "identifiers": [dict(entry) for entry in item.identifiers],
        "identity_attributes": [dict(entry) for entry in item.attributes],
        "kn_id": item.kn_id,
        "lifecycle": {"redirects": list(item.redirects), "state": item.state},
    }
    if verification is not None:
        document["verification"] = verification
    found = record_problems(document, "object_record", contract)
    if found:
        raise InterchangeError(found)
    return document


def observation_document(
    item: ObservationSnapshot, fields: list[dict[str, Any]], contract: InterchangeContract
) -> dict[str, Any]:
    """One observation record. Fields that cannot be carried are already losses."""
    document: dict[str, Any] = {
        "class": item.class_id,
        "contract_version": CONTRACT_VERSION,
        "fields": fields,
        "subject_class": item.subject_class,
        "subject_kn_id": item.subject_kn_id,
    }
    found = record_problems(document, "observation_record", contract)
    if found:
        raise InterchangeError(found)
    return document


def relation_document(
    item: RelationSnapshot, fields: list[dict[str, Any]], contract: InterchangeContract
) -> dict[str, Any]:
    """One relation record. The class supplies the relation type."""
    spec = contract.classes_by_id[item.class_id]
    document: dict[str, Any] = {
        "class": item.class_id,
        "contract_version": CONTRACT_VERSION,
        "fields": fields,
        "relation_type": spec.relation_type,
        "source_class": item.source_class,
        "source_kn_id": item.source_kn_id,
        "target_class": item.target_class,
        "target_kn_id": item.target_kn_id,
    }
    found = record_problems(document, "relation_record", contract)
    if found:
        raise InterchangeError(found)
    return document


def field_document(reading: Reading, spec: FieldSpec) -> tuple[dict[str, Any] | None, str | None]:
    """The field object, plus a loss reason when some of its metadata cannot be carried.

    A verification loss can still return the field. Any other loss returns no field.
    """
    if reading.change == "not_stated":
        return {"change": "not_stated", "field_id": reading.field_id}, None
    body = _stated(reading, spec)
    if body is None:
        reason = PROVENANCE_REASON if reading.provenance is None else VALUE_REASON
        return None, reason
    verification, unsupported = stamp(
        reading.verification, scope="field", field_id=reading.field_id
    )
    if verification is not None:
        body["verification"] = verification
    if _rejected(body, spec):
        return None, VALUE_REASON if reading.provenance is not None else PROVENANCE_REASON
    if unsupported:
        return body, VERIFICATION_REASON
    return body, None


def stamp(
    value: dict[str, Any] | None, *, scope: str, field_id: str | None = None
) -> tuple[dict[str, Any] | None, bool]:
    """Keep a complete stamp, including its purpose and target version.

    A stamp whose members are all null is omitted and is not a loss. A partial stamp,
    an unknown purpose, or a key the contract does not define is unsupported.
    """
    if not value:
        return None, False
    if all(item is None for item in value.values()):
        return None, False
    unsupported = any(_unsupported(key, item) for key, item in value.items())
    kept = {key: item for key, item in value.items() if key in _STAMP_KEYS and item is not None}
    kept["scope"] = scope
    if scope == "field" and field_id is not None:
        kept["field_id"] = field_id
    else:
        kept.pop("field_id", None)
    if any(key not in kept for key in _REQUIRED_STAMP) or kept.get("purpose") not in PURPOSES:
        return None, True
    if verification_problems(kept, ("verification",), scope=scope, field_id=field_id):
        return None, True
    return kept, unsupported


def _stated(reading: Reading, spec: FieldSpec) -> dict[str, Any] | None:
    if reading.provenance is None:
        return None
    body = _body(reading, spec)
    if body is None:
        return None
    if reading.conditions is not None:
        body["conditions"] = reading.conditions
    if reading.has_validity:
        body["validity"] = {"valid_from": reading.valid_from, "valid_to": reading.valid_to}
    body["provenance"] = dict(reading.provenance)
    return body


def _body(reading: Reading, spec: FieldSpec) -> dict[str, Any] | None:
    if reading.change == "emptied":
        return _missing(reading, "source_empty")
    if reading.has_value:
        return _valued(reading, spec)
    if reading.missing_reason is not None:
        return _missing(reading, reading.missing_reason)
    return None


def _valued(reading: Reading, spec: FieldSpec) -> dict[str, Any] | None:
    if spec.unit is not None and reading.unit not in {None, spec.unit}:
        return None
    body: dict[str, Any] = {
        "change": reading.change,
        "field_id": reading.field_id,
        "value": _value(reading, spec),
    }
    if spec.unit is not None:
        body["unit"] = spec.unit
    if reading.qualifier is not None:
        body["qualifier"] = reading.qualifier
    return body


def _missing(reading: Reading, reason: str) -> dict[str, Any]:
    return {"change": reading.change, "field_id": reading.field_id, "missing_reason": reason}


def _value(reading: Reading, spec: FieldSpec) -> Any:
    value = reading.value
    if spec.value_kind == "decimal" and isinstance(value, int) and not isinstance(value, bool):
        value = Decimal(value)
    if spec.value_kind == "decimal" and isinstance(value, Decimal):
        return decimal_text(value)
    if spec.value_kind == "integer" and not isinstance(value, bool) and not isinstance(value, int):
        return int(value)
    return value


def _unsupported(key: str, item: object) -> bool:
    return key not in _STAMP_KEYS or item is None


def _rejected(body: dict[str, Any], spec: FieldSpec) -> bool:
    if "value" in body and value_problems(body["value"], spec, ("value",)):
        return True
    provenance = body.get("provenance")
    if not isinstance(provenance, dict) or provenance_problems(provenance, ("provenance",)):
        return True
    return body.get("change") not in {"added", "changed", "unchanged", "emptied"}
