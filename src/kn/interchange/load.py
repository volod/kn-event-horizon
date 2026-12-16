"""Load the ODCS interchange contract and its frozen field and class catalogs."""

import hashlib
from functools import cache
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter, ValidationError

from kn.contracts.diagnostics import ContractError
from kn.contracts.document import read_document
from kn.contracts.lint import lint_contract
from kn.contracts.model import canonical
from kn.interchange.model import CATALOG_ROOT, ClassSpec, FieldSpec, InterchangeContract
from kn.interchange.profile import validate_profile

_FIELDS = TypeAdapter(tuple[FieldSpec, ...])
_CLASSES = TypeAdapter(tuple[ClassSpec, ...])


def load(root: Path) -> InterchangeContract:
    """Validate and cache the contract stored under `root`."""
    return _load(root.resolve())


@cache
def _load(root: Path) -> InterchangeContract:
    directory = root.joinpath(*CATALOG_ROOT)
    document = lint_contract(directory / "contract.odcs.json")
    validate_profile(document)
    fields_document = _catalog(directory / "fields.json", "fields")
    classes_document = _catalog(directory / "classes.json", "classes")
    try:
        fields = _FIELDS.validate_python(fields_document["fields"])
        classes = _CLASSES.validate_python(classes_document["classes"])
    except ValidationError as error:
        raise ContractError((), "catalog", "fix the interchange field or class catalog") from error
    _cross_check(fields, classes)
    digest = hashlib.sha256(
        canonical(
            {"classes": classes_document, "contract": document, "fields": fields_document}
        ).encode("ascii")
    ).hexdigest()
    return InterchangeContract(
        "0.1.0",
        digest,
        document,
        fields_document,
        classes_document,
        fields,
        classes,
        {field.field_id: field for field in fields},
        {item.id: item for item in classes},
    )


def _catalog(path: Path, key: str) -> dict[str, Any]:
    document = read_document(path)
    if set(document) != {key} or not isinstance(document[key], list):
        raise ContractError((key,), "catalog", "use a single catalog list")
    return document


def _cross_check(fields: tuple[FieldSpec, ...], classes: tuple[ClassSpec, ...]) -> None:
    field_ids = [field.field_id for field in fields]
    class_ids = [item.id for item in classes]
    if len(field_ids) != len(set(field_ids)) or len(class_ids) != len(set(class_ids)):
        raise ContractError((), "duplicate", "use each field ID and class ID once")
    by_class = dict(zip(class_ids, classes, strict=True))
    by_field = dict(zip(field_ids, fields, strict=True))
    objects = {item.id for item in classes if item.kind == "object"}
    for field in fields:
        if any(class_id not in by_class for class_id in field.classes):
            raise ContractError(("fields",), "reference", "name a known class on every field")
    for item in classes:
        _class_refs(item, by_field, objects)


def _class_refs(item: ClassSpec, fields: dict[str, FieldSpec], objects: set[str]) -> None:
    if item.kind == "object":
        _object_refs(item, fields)
    elif item.kind == "observation":
        if any(class_id not in objects for class_id in item.subject_classes):
            raise ContractError(("classes",), "reference", "observe an object class")
    elif item.source_class not in objects or item.target_class not in objects:
        raise ContractError(("classes",), "reference", "relate two object classes")


def _object_refs(item: ClassSpec, fields: dict[str, FieldSpec]) -> None:
    declared = [attribute.field_id for attribute in item.attributes]
    if len(declared) != len(set(declared)):
        raise ContractError(("classes",), "duplicate", "declare each identity attribute once")
    for field_id in declared:
        spec = fields.get(field_id)
        if spec is None or item.id not in spec.classes:
            raise ContractError(
                ("classes",), "reference", "use a field of this class as an attribute"
            )
    for key in item.blocking_keys:
        if not key or any(field_id not in declared for field_id in key):
            raise ContractError(
                ("classes",), "reference", "build each blocking key from attributes"
            )
