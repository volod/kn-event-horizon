"""Build a contract snapshot from a fixture file or a catalog directory."""

from pathlib import Path
from typing import Any

from pydantic import TypeAdapter, ValidationError

from kn.contracts.diagnostics import ContractError
from kn.contracts.document import read_document
from kn.contracts.model import canonical
from kn.interchange.evolution.model import ClassView, ContractView, FieldView, parse_version
from kn.interchange.model import ClassSpec, FieldSpec

_FIELDS = TypeAdapter(tuple[FieldSpec, ...])
_CLASSES = TypeAdapter(tuple[ClassSpec, ...])
_VALUE_KIND = {
    "string": "text",
    "integer": "integer",
    "number": "decimal",
    "boolean": "boolean",
    "date": "date",
    "timestamp": "timestamp",
    "array": "array",
}


def load_contract_view(path: Path) -> ContractView:
    """Load one snapshot file, or a `fields.json` catalog directory named with its version."""
    if path.is_file():
        return _view(read_document(path))
    if not path.is_dir():
        raise ContractError((), "snapshot", "use a contract snapshot or catalog directory")
    parse_version(path.name)
    fields = _catalog_fields(path / "fields.json")
    classes = _catalog_classes(path / "classes.json")
    odcs = path / "contract.odcs.json"
    if odcs.is_file():
        for field_id, view in wire_fields(read_document(odcs)).items():
            fields.setdefault(field_id, view)
    return ContractView(version=path.name, fields=fields, classes=classes)


def wire_fields(document: dict[str, Any]) -> dict[str, FieldView]:
    """Field views for ODCS properties that carry `kn.fieldId`, excluding object nodes."""
    found: dict[str, FieldView] = {}
    _walk(document, found)
    return found


def _view(document: dict[str, Any]) -> ContractView:
    try:
        view = ContractView.model_validate(document)
    except ValidationError:
        raise ContractError((), "snapshot", "use a contract snapshot") from None
    parse_version(view.version)
    return view


def _catalog_fields(path: Path) -> dict[str, FieldView]:
    specs = _validate(path, "fields", _FIELDS)
    return {spec.field_id: _field_view(spec) for spec in specs}


def _catalog_classes(path: Path) -> dict[str, ClassView]:
    specs = _validate(path, "classes", _CLASSES)
    return {spec.id: _class_view(spec) for spec in specs}


def _validate(path: Path, key: str, adapter: TypeAdapter[Any]) -> tuple[Any, ...]:
    rows = read_document(path).get(key)
    try:
        specs = adapter.validate_python(rows)
    except ValidationError:
        raise ContractError((key,), "catalog", "fix the interchange catalog") from None
    return tuple(specs)


def _field_view(spec: FieldSpec) -> FieldView:
    return FieldView(
        value_kind=spec.value_kind,
        logical_type=spec.logical_type,
        unit=spec.unit,
        enum=spec.enum,
        compatibility=spec.compatibility,
        aliases=spec.aliases,
        storage_field_id=spec.storage_field_id,
        classes=spec.classes,
        partial_date=spec.partial_date,
    )


def _class_view(spec: ClassSpec) -> ClassView:
    payload = {
        "attributes": [
            {"field_id": item.field_id, "normalizer": item.normalizer} for item in spec.attributes
        ],
        "blocking_keys": [list(key) for key in spec.blocking_keys],
        "relation_type": spec.relation_type,
        "source_class": spec.source_class,
        "subject_classes": list(spec.subject_classes),
        "target_class": spec.target_class,
    }
    return ClassView(kind=spec.kind, signature=canonical(payload))


def _walk(node: object, found: dict[str, FieldView]) -> None:
    if isinstance(node, dict):
        _consider(node, found)
        for value in node.values():
            _walk(value, found)
    elif isinstance(node, list):
        for item in node:
            _walk(item, found)


def _consider(node: dict[str, Any], found: dict[str, FieldView]) -> None:
    field_id = _custom(node, "kn.fieldId")
    logical = node.get("logicalType")
    if not isinstance(field_id, str) or not isinstance(logical, str) or logical == "object":
        return
    if field_id in found:
        raise ContractError(("schema",), "duplicate", "use each interchange field ID once")
    found[field_id] = _wire_view(node, logical)


def _wire_view(node: dict[str, Any], logical: str) -> FieldView:
    enum = _enum(node)
    constraint = _constraint(node, enum)
    description = node.get("description")
    kind = "enum" if enum else _VALUE_KIND.get(logical, logical)
    return FieldView(
        value_kind=kind,
        logical_type=logical,
        required=bool(node.get("required")),
        enum=enum,
        documentation=description if isinstance(description, str) else "",
        constraint=constraint,
        accepts=constraint,
    )


def _enum(node: dict[str, Any]) -> tuple[str, ...]:
    value = _custom(node, "kn.enum")
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        return ()
    return tuple(value)


def _constraint(node: dict[str, Any], enum: tuple[str, ...]) -> str:
    options = _mapping(node.get("logicalTypeOptions"))
    items = _mapping(node.get("items"))
    item_options = _mapping(items.get("logicalTypeOptions"))
    payload = {
        "enum": list(enum),
        "format": options.get("format"),
        "item_pattern": item_options.get("pattern"),
        "item_type": items.get("logicalType"),
        "max": options.get("maximum"),
        "min": options.get("minimum"),
        "pattern": options.get("pattern"),
        "required": bool(node.get("required")),
        "unique": options.get("uniqueItems"),
    }
    return canonical(payload)


def _custom(node: dict[str, Any], name: str) -> object:
    props = node.get("customProperties")
    if not isinstance(props, list):
        return None
    for item in props:
        if isinstance(item, dict) and item.get("property") == name:
            return item.get("value")
    return None


def _mapping(value: object) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    return {}
