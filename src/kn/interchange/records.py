"""Semantic checks for object, observation and relation records."""

from datetime import datetime
from typing import Any

from kn.contracts.diagnostics import ContractError, Location
from kn.interchange.errors import problem
from kn.interchange.model import (
    MISSING_REASONS,
    ClassSpec,
    FieldSpec,
    InterchangeContract,
    document_name,
)
from kn.interchange.values import (
    instant_problems,
    provenance_problems,
    validity_problems,
    value_problems,
    verification_problems,
)

_NOT_STATED_ABSENT = (
    "value",
    "missing_reason",
    "unit",
    "qualifier",
    "conditions",
    "validity",
    "provenance",
    "verification",
)
# Conditions name the reading, so a field without a value keeps them.
_EMPTIED_ABSENT = ("value", "unit", "qualifier")
_WITH_VALUE = ("unit", "qualifier")


def record_problems(
    document: dict[str, Any], schema_name: str, contract: InterchangeContract
) -> list[ContractError]:
    spec = contract.classes_by_id.get(str(document.get("class")))
    if spec is None or document_name(contract, spec.id) != schema_name:
        return [problem(("class",), "reference", "use a class of this document")]
    found = _version(document)
    if schema_name == "object_record":
        found.extend(_object(document, spec, contract))
    elif schema_name == "observation_record":
        found.extend(_observation(document, spec))
    else:
        found.extend(_relation(document, spec))
    found.extend(_fields(document.get("fields"), spec.id, contract))
    if "verification" in document:
        found.extend(
            verification_problems(document["verification"], ("verification",), scope="record")
        )
    return found


def _version(document: dict[str, Any]) -> list[ContractError]:
    if document.get("contract_version") == "0.1.0":
        return []
    return [problem(("contract_version",), "version", "use interchange contract 0.1.0")]


def _object(
    document: dict[str, Any], spec: ClassSpec, contract: InterchangeContract
) -> list[ContractError]:
    found = _lifecycle(document)
    found.extend(_classes(document.get("classes"), spec.id))
    found.extend(identifier_problems(document.get("identifiers", ())))
    found.extend(_attributes(document.get("identity_attributes", ()), spec, contract))
    return found


def _observation(document: dict[str, Any], spec: ClassSpec) -> list[ContractError]:
    if document.get("subject_class") in spec.subject_classes:
        return []
    return [problem(("subject_class",), "reference", "use a subject class of this observation")]


def _relation(document: dict[str, Any], spec: ClassSpec) -> list[ContractError]:
    found: list[ContractError] = []
    if document.get("relation_type") != spec.relation_type:
        found.append(
            problem(("relation_type",), "reference", "use the relation type of this class")
        )
    if document.get("source_class") != spec.source_class:
        found.append(
            problem(("source_class",), "reference", "use the source class of this relation")
        )
    if document.get("target_class") != spec.target_class:
        found.append(
            problem(("target_class",), "reference", "use the target class of this relation")
        )
    if document.get("source_kn_id") == document.get("target_kn_id"):
        found.append(problem(("target_kn_id",), "reference", "relate two distinct objects"))
    return found


def _classes(items: object, class_id: str) -> list[ContractError]:
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        return [problem(("classes",), "reference", "list the classes of the object")]
    found: list[ContractError] = []
    if class_id not in {item.get("class") for item in items}:
        found.append(problem(("classes",), "reference", "include the class of the record"))
    for index, item in enumerate(items):
        start, end = item.get("valid_from"), item.get("valid_to")
        path: Location = ("classes", index)
        for name, value in (("valid_from", start), ("valid_to", end)):
            if value is not None:
                found.extend(instant_problems(value, (*path, name)))
        if isinstance(start, str) and isinstance(end, str) and not found and _after(start, end):
            found.append(problem(path, "validity", "end a class after its start"))
    return found


def _after(start: str, end: str) -> bool:
    return datetime.fromisoformat(start) > datetime.fromisoformat(end)


def _lifecycle(document: dict[str, Any]) -> list[ContractError]:
    lifecycle = document.get("lifecycle")
    if not isinstance(lifecycle, dict):
        return [problem(("lifecycle",), "lifecycle", "state the identity lifecycle")]
    redirects = lifecycle.get("redirects")
    state = lifecycle.get("state")
    if not isinstance(redirects, list) or not isinstance(state, str):
        return [problem(("lifecycle",), "lifecycle", "state the identity lifecycle")]
    if not all(isinstance(item, str) for item in redirects):
        return [problem(("lifecycle", "redirects"), "lifecycle", "redirect with kn: identifiers")]
    path: Location = ("lifecycle", "redirects")
    if len(redirects) != len(set(redirects)) or document.get("kn_id") in redirects:
        return [problem(path, "lifecycle", "redirect to other objects, once each")]
    if state == "split":
        if len(redirects) < 2:
            return [problem(path, "lifecycle", "name at least two successors of a split")]
        return []
    expected = 1 if state == "merged" else 0
    if len(redirects) == expected:
        return []
    hint = (
        "name the survivor of a merge"
        if state == "merged"
        else "do not redirect an active or retired object"
    )
    return [problem(path, "lifecycle", hint)]


def identifier_problems(items: object) -> list[ContractError]:
    if not isinstance(items, list):
        return [problem(("identifiers",), "reference", "list identifiers")]
    found: list[ContractError] = []
    seen: set[tuple[object, object]] = set()
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            found.append(problem(("identifiers", index), "reference", "use an identifier object"))
            continue
        namespace = item.get("namespace")
        native = item.get("native_id")
        if isinstance(namespace, str) and isinstance(native, str):
            key = (namespace, native)
            if key in seen:
                found.append(
                    problem(("identifiers", index), "reference", "use each identifier once")
                )
            seen.add(key)
        if not isinstance(native, str) or not native.strip() or "\x00" in native:
            found.append(
                problem(("identifiers", index, "native_id"), "reference", "use a native ID")
            )
        found.extend(
            _interval(item.get("valid_from"), item.get("valid_to"), ("identifiers", index))
        )
    return found


def _interval(start: object, end: object, path: Location) -> list[ContractError]:
    if start is None and end is None:
        return []
    return validity_problems({"valid_from": start, "valid_to": end}, path)


def _attributes(
    items: object, spec: ClassSpec, contract: InterchangeContract
) -> list[ContractError]:
    if not isinstance(items, list):
        return [problem(("identity_attributes",), "reference", "list identity attributes")]
    declared = {item.field_id: item.normalizer for item in spec.attributes}
    found: list[ContractError] = []
    present: set[str] = set()
    for index, item in enumerate(items):
        found.extend(_attribute(item, index, declared, present, contract))
    if not any(set(key) <= present for key in spec.blocking_keys):
        found.append(
            problem(("identity_attributes",), "reference", "include one complete blocking key")
        )
    return found


def _attribute(
    item: object,
    index: int,
    declared: dict[str, str],
    present: set[str],
    contract: InterchangeContract,
) -> list[ContractError]:
    path: Location = ("identity_attributes", index)
    if not isinstance(item, dict):
        return [problem(path, "reference", "use an identity attribute")]
    field_id = item.get("field_id")
    if not isinstance(field_id, str) or field_id not in declared:
        return [
            problem((*path, "field_id"), "reference", "use an identity attribute of this class")
        ]
    if field_id in present:
        return [problem((*path, "field_id"), "reference", "use each identity attribute once")]
    present.add(field_id)
    found: list[ContractError] = []
    if item.get("normalizer") != declared[field_id]:
        found.append(problem((*path, "normalizer"), "reference", "use the attribute's normalizer"))
    for name in ("original", "normalized"):
        text = item.get(name)
        if not isinstance(text, str) or not text.strip() or "\x00" in text:
            found.append(problem((*path, name), "reference", "use a published attribute value"))
    spec = contract.fields_by_id[field_id]
    if spec.value_kind == "kn_id":
        found.extend(value_problems(item.get("normalized"), spec, (*path, "normalized")))
    return found


def _fields(items: object, class_id: str, contract: InterchangeContract) -> list[ContractError]:
    if not isinstance(items, list):
        return [problem(("fields",), "reference", "list fields")]
    found: list[ContractError] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        found.extend(_field(item, index, class_id, seen, contract))
    return found


def _field(
    item: object, index: int, class_id: str, seen: set[str], contract: InterchangeContract
) -> list[ContractError]:
    path: Location = ("fields", index)
    if not isinstance(item, dict):
        return [problem(path, "reference", "use a field object")]
    field_id = item.get("field_id")
    spec = contract.fields_by_id.get(field_id) if isinstance(field_id, str) else None
    if spec is None or class_id not in spec.classes:
        return [problem((*path, "field_id"), "reference", "use a field ID of this class")]
    if field_id in seen:
        return [problem((*path, "field_id"), "reference", "use each field ID once on a record")]
    assert isinstance(field_id, str)
    seen.add(field_id)
    found = _change(item, path)
    if "provenance" in item and isinstance(item["provenance"], dict):
        found.extend(provenance_problems(item["provenance"], (*path, "provenance")))
    if "verification" in item and isinstance(item["verification"], dict):
        found.extend(
            verification_problems(
                item["verification"], (*path, "verification"), scope="field", field_id=field_id
            )
        )
    if "validity" in item and isinstance(item["validity"], dict):
        found.extend(validity_problems(item["validity"], (*path, "validity")))
    if "value" in item and item.get("change") in {"added", "changed", "unchanged"}:
        found.extend(value_problems(item["value"], spec, (*path, "value")))
    found.extend(_unit(item, spec, path))
    return found


def _change(item: dict[str, Any], path: Location) -> list[ContractError]:
    change = item.get("change")
    if change == "not_stated":
        return _absent(item, path, _NOT_STATED_ABSENT)
    if change == "emptied":
        found = _absent(item, path, _EMPTIED_ABSENT)
        if item.get("missing_reason") != "source_empty":
            found.append(
                problem(
                    (*path, "missing_reason"), "missing_reason", "use source_empty when emptied"
                )
            )
        if "provenance" not in item:
            found.append(
                problem(
                    (*path, "provenance"), "provenance", "include provenance for an emptied field"
                )
            )
        return found
    if change not in {"added", "changed", "unchanged"}:
        return [problem((*path, "change"), "change", "use a field change")]
    return _stated(item, path)


def _stated(item: dict[str, Any], path: Location) -> list[ContractError]:
    has_value = "value" in item
    has_missing = "missing_reason" in item
    found: list[ContractError] = []
    if has_value == has_missing:
        found.append(
            problem(path, "missing_reason", "set a value or a missing reason, and not both")
        )
    if item.get("missing_reason") == "source_empty":
        found.append(
            problem(
                (*path, "missing_reason"), "missing_reason", "use source_empty only when emptied"
            )
        )
    elif has_missing and item.get("missing_reason") not in MISSING_REASONS:
        found.append(
            problem((*path, "missing_reason"), "missing_reason", "use a known missing reason")
        )
    if "provenance" not in item:
        found.append(
            problem((*path, "provenance"), "provenance", "include provenance for a stated field")
        )
    if not has_value:
        found.extend(_absent(item, path, _WITH_VALUE))
    return found


def _absent(item: dict[str, Any], path: Location, names: tuple[str, ...]) -> list[ContractError]:
    return [
        problem((*path, name), "change", "omit this property for the field change")
        for name in names
        if name in item
    ]


def _unit(item: dict[str, Any], spec: FieldSpec, path: Location) -> list[ContractError]:
    if "unit" in item and "value" not in item:
        return [problem((*path, "unit"), "unit", "omit the unit when the field has no value")]
    if "value" not in item:
        return []
    if spec.unit is None and "unit" in item:
        return [problem((*path, "unit"), "unit", "omit a unit this field does not declare")]
    if spec.unit is not None and item.get("unit") != spec.unit:
        return [problem((*path, "unit"), "unit", "use the field's normalized unit")]
    return []
