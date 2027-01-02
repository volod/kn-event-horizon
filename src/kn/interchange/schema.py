"""Compile the interchange ODCS profile to self-contained JSON Schema documents."""

from typing import Any

from jsonschema import Draft202012Validator

from kn.contracts.diagnostics import ContractError
from kn.contracts.field_exports import DATE_PATTERN, decimal_pattern
from kn.contracts.sqlalchemy import INTEGER_MAX, INTEGER_MIN
from kn.evidence.records import NUMBER_INTEGER_DIGITS, NUMBER_SCALE
from kn.instants import TIMESTAMP_PATTERN
from kn.interchange.model import EXCLUSION_REASONS, FieldSpec, InterchangeContract
from kn.interchange.values import CONCEPT_PATTERN
from kn.keys.forms import KN_ID_PATTERN
from kn.partial_dates import PARTIAL_DATE

DRAFT = "https://json-schema.org/draft/2020-12/schema"
_PRECISION = NUMBER_INTEGER_DIGITS + NUMBER_SCALE
_SCALAR = {"anyOf": [{"type": "string"}, {"type": "number"}, {"type": "boolean"}, {"type": "null"}]}
_CONDITIONS = {"type": "object", "additionalProperties": _SCALAR}
_EQUALS = {
    "anyOf": [
        {"type": "string", "minLength": 1},
        {"type": "integer", "minimum": INTEGER_MIN, "maximum": INTEGER_MAX},
        {"type": "boolean"},
    ]
}
_ABSENT = (
    "value",
    "missing_reason",
    "unit",
    "qualifier",
    "conditions",
    "validity",
    "provenance",
    "verification",
)
_EMPTIED_ABSENT = ("value", "unit", "qualifier")
_STATED_MISSING = (
    "not_found",
    "not_disclosed",
    "requires_vendor_quote",
    "cannot_verify",
    "not_applicable",
)


def compile_schemas(contract: InterchangeContract) -> dict[str, dict[str, Any]]:
    """One Draft 2020-12 document per interchange record, with shared definitions inlined."""
    elements = {element["name"]: element for element in contract.document["schema"]}
    compiled = {
        name: _object(element, contract)
        for name, element in elements.items()
        if element["physicalType"] == "definition"
    }
    documents = {}
    for name, element in elements.items():
        if element["physicalType"] != "document":
            continue
        body = _object(element, contract)
        schema = {
            "$schema": DRAFT,
            "$id": f"urn:kn:interchange:{contract.version}:{name}",
            "title": name,
            "x-kn-contract-id": contract.contract_id,
            "x-kn-contract-version": contract.version,
            "x-kn-contract-digest": contract.digest,
            "$defs": compiled,
            **body,
        }
        Draft202012Validator.check_schema(schema)
        documents[name] = schema
    return documents


def _object(element: dict[str, Any], contract: InterchangeContract) -> dict[str, Any]:
    properties = {}
    required = []
    for prop in element["properties"]:
        properties[prop["name"]] = _property(prop)
        if prop.get("required"):
            required.append(prop["name"])
    schema: dict[str, Any] = {
        "additionalProperties": False,
        "properties": properties,
        "type": "object",
    }
    if required:
        schema["required"] = required
    if description := element.get("description"):
        schema["description"] = description
    return _refine(element["name"], schema, contract)


def _property(prop: dict[str, Any]) -> dict[str, Any]:
    logical = prop["logicalType"]
    if logical == "array":
        schema = _array(prop)
    elif logical == "object":
        schema = _object_property(prop)
    else:
        schema = _scalar(prop)
    if field_id := _field_id(prop):
        schema["x-kn-field-id"] = field_id
    return schema


def _field_id(prop: dict[str, Any]) -> str | None:
    for item in prop.get("customProperties", []):
        if item["property"] == "kn.fieldId":
            return str(item["value"])
    return None


def _array(prop: dict[str, Any]) -> dict[str, Any]:
    schema: dict[str, Any] = {"type": "array", "items": _items(prop["items"])}
    options = prop.get("logicalTypeOptions") or {}
    for key in ("minItems", "maxItems", "uniqueItems"):
        if key in options:
            schema[key] = options[key]
    return schema


def _items(items: dict[str, Any]) -> dict[str, Any]:
    if items["logicalType"] == "object" and "physicalName" in items:
        return {"$ref": f"#/$defs/{items['physicalName']}"}
    if items["logicalType"] == "object":
        return {"type": "object"}
    return _scalar(items)


def _object_property(prop: dict[str, Any]) -> dict[str, Any]:
    if "physicalName" in prop:
        return {"$ref": f"#/$defs/{prop['physicalName']}"}
    if "properties" in prop:
        raise ContractError(("properties",), "profile", "name a definition for a nested object")
    return {"type": "object"}


def _scalar(prop: dict[str, Any]) -> dict[str, Any]:
    logical = prop["logicalType"]
    options = prop.get("logicalTypeOptions") or {}
    schema = _scalar_type(logical, options)
    enum = _enum(prop)
    if enum:
        schema["enum"] = enum
    if description := prop.get("description"):
        schema["description"] = description
    return schema


def _scalar_type(logical: str, options: dict[str, Any]) -> dict[str, Any]:
    if logical == "timestamp":
        return {"type": "string", "format": "date-time", "pattern": TIMESTAMP_PATTERN}
    if logical == "date":
        return {"type": "string", "format": "date", "pattern": DATE_PATTERN}
    if logical == "integer":
        return {
            "type": "integer",
            "minimum": options.get("minimum", INTEGER_MIN),
            "maximum": options.get("maximum", INTEGER_MAX),
        }
    if logical == "boolean":
        return {"type": "boolean"}
    if logical == "number":
        return {"type": "number"}
    schema: dict[str, Any] = {"type": "string"}
    for key in ("pattern", "minLength", "maxLength"):
        if key in options:
            schema[key] = options[key]
    return schema


def _enum(prop: dict[str, Any]) -> list[str] | None:
    for item in prop.get("customProperties", []):
        if item["property"] == "kn.enum":
            return list(item["value"])
    return None


def _refine(name: str, schema: dict[str, Any], contract: InterchangeContract) -> dict[str, Any]:
    refiner = _REFINERS.get(name)
    if refiner is None:
        return schema
    return refiner(schema, contract)


def _replace(properties: dict[str, Any], name: str, body: dict[str, Any]) -> None:
    field_id = properties[name].get("x-kn-field-id")
    properties[name] = {**body, "x-kn-field-id": field_id} if field_id else body


def _refine_field(schema: dict[str, Any], contract: InterchangeContract) -> dict[str, Any]:
    schema["properties"]["field_id"]["enum"] = sorted(contract.fields_by_id)
    _replace(schema["properties"], "value", {})
    _replace(schema["properties"], "conditions", _CONDITIONS)
    schema["allOf"] = [*_change_rules(), *_value_rules(contract)]
    return schema


def _change_rules() -> list[dict[str, Any]]:
    return [
        _when("not_stated", _without(_ABSENT)),
        _when(
            "emptied",
            {
                "required": ["missing_reason", "provenance"],
                "properties": {"missing_reason": {"const": "source_empty"}},
                **_without(_EMPTIED_ABSENT),
            },
        ),
        _when(
            ["added", "changed", "unchanged"],
            {
                "required": ["provenance"],
                "oneOf": [
                    {"required": ["value"], "not": {"required": ["missing_reason"]}},
                    {
                        "required": ["missing_reason"],
                        "not": {"required": ["value"]},
                        "properties": {"missing_reason": {"enum": list(_STATED_MISSING)}},
                    },
                ],
            },
        ),
    ]


def _when(change: str | list[str], then: dict[str, Any]) -> dict[str, Any]:
    condition: dict[str, Any] = {"const": change} if isinstance(change, str) else {"enum": change}
    return {
        "if": {"properties": {"change": condition}, "required": ["change"]},
        "then": then,
    }


def _without(names: tuple[str, ...]) -> dict[str, Any]:
    return {"not": {"anyOf": [{"required": [name]} for name in names]}}


def _value_rules(contract: InterchangeContract) -> list[dict[str, Any]]:
    return [
        {
            "if": {
                "properties": {"field_id": {"const": spec.field_id}},
                "required": ["field_id"],
            },
            "then": {"properties": {"value": _value_schema(spec)}},
        }
        for spec in sorted(contract.fields, key=lambda item: item.field_id)
    ]


def _value_schema(spec: FieldSpec) -> dict[str, Any]:
    if spec.value_kind == "integer":
        return {"type": "integer", "minimum": INTEGER_MIN, "maximum": INTEGER_MAX}
    if spec.value_kind == "decimal":
        return {"type": "string", "pattern": decimal_pattern(_PRECISION, NUMBER_SCALE)}
    if spec.value_kind == "boolean":
        return {"type": "boolean"}
    if spec.value_kind == "date":
        return {"type": "string", "pattern": PARTIAL_DATE if spec.partial_date else DATE_PATTERN}
    if spec.value_kind == "timestamp":
        return {"type": "string", "pattern": TIMESTAMP_PATTERN}
    if spec.value_kind == "kn_id":
        return {"type": "string", "pattern": KN_ID_PATTERN}
    if spec.value_kind == "json":
        return _CONDITIONS
    if spec.value_kind == "enum":
        return {"type": "string", "enum": list(spec.enum)}
    if spec.value_kind == "concept":
        return {"type": "string", "pattern": CONCEPT_PATTERN}
    return {"type": "string"}


def _nullable_timestamp() -> dict[str, Any]:
    return {"anyOf": [{"type": "string", "pattern": TIMESTAMP_PATTERN}, {"type": "null"}]}


def _refine_validity(schema: dict[str, Any], contract: InterchangeContract) -> dict[str, Any]:
    del contract
    _replace(schema["properties"], "valid_from", _nullable_timestamp())
    _replace(schema["properties"], "valid_to", _nullable_timestamp())
    schema["required"] = ["valid_from", "valid_to"]
    schema["allOf"] = [
        {
            "not": {
                "properties": {"valid_from": {"type": "null"}, "valid_to": {"type": "null"}},
                "required": ["valid_from", "valid_to"],
            }
        }
    ]
    return schema


def _class_enum(schema: dict[str, Any], contract: InterchangeContract, kind: str) -> None:
    schema["properties"]["class"]["enum"] = sorted(
        item.id for item in contract.classes if item.kind == kind
    )


def _object_ids(contract: InterchangeContract) -> list[str]:
    return sorted(item.id for item in contract.classes if item.kind == "object")


def _refine_object_class(schema: dict[str, Any], _contract: InterchangeContract) -> dict[str, Any]:
    _replace(schema["properties"], "valid_to", _nullable_timestamp())
    return schema


def _refine_object(schema: dict[str, Any], contract: InterchangeContract) -> dict[str, Any]:
    _class_enum(schema, contract, "object")
    return schema


def _refine_observation(schema: dict[str, Any], contract: InterchangeContract) -> dict[str, Any]:
    _class_enum(schema, contract, "observation")
    schema["properties"]["subject_class"]["enum"] = _object_ids(contract)
    return schema


def _refine_relation(schema: dict[str, Any], contract: InterchangeContract) -> dict[str, Any]:
    _class_enum(schema, contract, "relation")
    schema["properties"]["source_class"]["enum"] = _object_ids(contract)
    schema["properties"]["target_class"]["enum"] = _object_ids(contract)
    schema["properties"]["relation_type"]["enum"] = sorted(
        item.relation_type for item in contract.classes if item.relation_type is not None
    )
    return schema


def _refine_scope(schema: dict[str, Any], contract: InterchangeContract) -> dict[str, Any]:
    schema["properties"]["classes"]["items"]["enum"] = sorted(contract.classes_by_id)
    return schema


def _refine_filter(schema: dict[str, Any], contract: InterchangeContract) -> dict[str, Any]:
    schema["properties"]["field_id"]["enum"] = sorted(contract.fields_by_id)
    _replace(schema["properties"], "equals", _EQUALS)
    return schema


def _refine_file(schema: dict[str, Any], contract: InterchangeContract) -> dict[str, Any]:
    schema["properties"]["class"]["enum"] = sorted(contract.classes_by_id)
    return schema


def _refine_loss_item(schema: dict[str, Any], contract: InterchangeContract) -> dict[str, Any]:
    schema["properties"]["class"]["enum"] = sorted(contract.classes_by_id)
    schema["properties"]["field_id"]["enum"] = sorted(contract.fields_by_id)
    return schema


def _refine_manifest(schema: dict[str, Any], contract: InterchangeContract) -> dict[str, Any]:
    del contract
    _replace(
        schema["properties"],
        "watermark",
        {"anyOf": [{"type": "string", "minLength": 1, "maxLength": 200}, {"type": "null"}]},
    )
    schema["properties"]["excluded_counts"]["minItems"] = len(EXCLUSION_REASONS)
    schema["properties"]["excluded_counts"]["maxItems"] = len(EXCLUSION_REASONS)
    return schema


_REFINERS = {
    "field": _refine_field,
    "validity": _refine_validity,
    "filter": _refine_filter,
    "scope": _refine_scope,
    "file_entry": _refine_file,
    "loss_item": _refine_loss_item,
    "package_manifest": _refine_manifest,
    "object_class": _refine_object_class,
    "object_record": _refine_object,
    "observation_record": _refine_observation,
    "relation_record": _refine_relation,
}
