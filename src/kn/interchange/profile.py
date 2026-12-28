"""The interchange ODCS profile: documents and definitions, and no storage tables."""

from typing import Any

from kn.contracts.diagnostics import ContractError, Location

# Names the compiler refines. Adding one is a contract change, not a silent extra file.
EXPECTED_PHYSICAL = {
    "identifier": "definition",
    "identity_attribute": "definition",
    "provenance": "definition",
    "validity": "definition",
    "verification": "definition",
    "lifecycle": "definition",
    "object_class": "definition",
    "field": "definition",
    "rights": "definition",
    "file_entry": "definition",
    "excluded_count": "definition",
    "loss_item": "definition",
    "filter": "definition",
    "scope": "definition",
    "counts": "definition",
    "object_record": "document",
    "observation_record": "document",
    "relation_record": "document",
    "package_manifest": "document",
    "loss_report": "document",
}


def validate_profile(document: dict[str, Any]) -> None:
    """Refuse a storage contract or a document the interchange compiler does not refine."""
    if document.get("id") != "kn.interchange" or document.get("version") != "0.1.0":
        raise ContractError(("id",), "version", "use interchange contract kn.interchange 0.1.0")
    if any(
        item.get("property") == "kn.storageSchema" for item in document.get("customProperties", [])
    ):
        raise ContractError(("customProperties",), "profile", "do not assign a storage schema")
    elements = document.get("schema")
    if not isinstance(elements, list):
        raise ContractError(("schema",), "profile", "define the interchange documents")
    physical = {element.get("name"): element.get("physicalType") for element in elements}
    if physical != EXPECTED_PHYSICAL:
        raise ContractError(
            ("schema",), "profile", "define the interchange documents and no tables"
        )
    definitions = {name for name, kind in EXPECTED_PHYSICAL.items() if kind == "definition"}
    seen: set[str] = set()
    for index, element in enumerate(elements):
        if element.get("logicalType") != "object":
            raise ContractError(("schema", index, "logicalType"), "profile", "use object elements")
        _properties(element.get("properties"), definitions, seen, ("schema", index, "properties"))


def _properties(properties: object, definitions: set[str], seen: set[str], path: Location) -> None:
    if not isinstance(properties, list) or not properties:
        raise ContractError(path, "profile", "define at least one property")
    names = [item.get("name") for item in properties if isinstance(item, dict)]
    if len(names) != len(properties) or len(names) != len(set(names)):
        raise ContractError(path, "duplicate", "name every property once")
    for index, prop in enumerate(properties):
        _property(prop, definitions, seen, (*path, index))


def _property(prop: dict[str, Any], definitions: set[str], seen: set[str], path: Location) -> None:
    logical = prop.get("logicalType")
    if not isinstance(logical, str):
        raise ContractError(path, "profile", "type every property")
    _field_id(prop, seen, path)
    if logical == "array":
        _items(prop.get("items"), definitions, seen, (*path, "items"))
    elif logical == "object":
        _object(prop, definitions, seen, path)


def _object(prop: dict[str, Any], definitions: set[str], seen: set[str], path: Location) -> None:
    name = prop.get("physicalName")
    if name is not None and name not in definitions:
        raise ContractError((*path, "physicalName"), "reference", "name a definition schema")
    if "properties" in prop:
        _properties(prop["properties"], definitions, seen, (*path, "properties"))


def _items(items: object, definitions: set[str], seen: set[str], path: Location) -> None:
    if not isinstance(items, dict) or not isinstance(items.get("logicalType"), str):
        raise ContractError(path, "profile", "type every array item")
    if items["logicalType"] == "object":
        _object(items, definitions, seen, path)
    elif items["logicalType"] == "array":
        _items(items.get("items"), definitions, seen, (*path, "items"))


def _field_id(prop: dict[str, Any], seen: set[str], path: Location) -> None:
    found = [
        item.get("value")
        for item in prop.get("customProperties", [])
        if isinstance(item, dict) and item.get("property") == "kn.fieldId"
    ]
    if len(found) != 1 or not isinstance(found[0], str):
        raise ContractError(path, "fieldId", "give every interchange property one kn.fieldId")
    if found[0] in seen:
        raise ContractError(path, "fieldId", "use each interchange field ID once")
    seen.add(found[0])
