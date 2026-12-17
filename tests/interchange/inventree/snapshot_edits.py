"""The reviewed target snapshot, its profile, and edited copies that stand for a drifted schema."""

from pathlib import Path
from typing import Any

from kn.interchange.evolution.facts_model import SchemaSnapshot
from kn.interchange.inventree.profiles import InventreeProfile, load_profiles
from kn.interchange.inventree.release import load_release
from kn.interchange.inventree.snapshots import load_stored, sealed

ROOT = Path(__file__).resolve().parents[3]
TARGET = str(load_release(ROOT).api_version)

Json = dict[str, Any]


def target() -> SchemaSnapshot:
    snapshot = load_stored(ROOT, TARGET)
    assert snapshot is not None, "the target release has a reviewed snapshot"
    return snapshot


def target_profile() -> InventreeProfile:
    profile = next(item for item in load_profiles(ROOT) if item.covers(target()))
    return profile


def edited(edits: list[Json]) -> SchemaSnapshot:
    value = target().model_dump(mode="json")
    for edit in edits:
        _apply(value, edit)
    return sealed(SchemaSnapshot.model_validate(value))


def _apply(value: Json, edit: Json) -> None:
    resource = next(item for item in value["resources"] if item["resource"] == edit["resource"])
    if edit["edit"] == "remove_resource":
        value["resources"].remove(resource)
        return
    for operation in resource["operations"]:
        _EDITS[edit["edit"]](operation, edit)


def _remove_field(operation: Json, edit: Json) -> None:
    operation["fields"] = [f for f in operation["fields"] if f["name"] != edit["field"]]


def _rename(items: list[Json], name: str, new: str) -> None:
    for item in items:
        if item["name"] == name:
            item["name"] = item["id"] = new


def _read_only(operation: Json, edit: Json) -> None:
    for field in operation["fields"]:
        if field["name"] == edit["field"] and operation["method"] != "GET":
            field.update(read_only=True, required=False, required_on_create=False)


_EDITS = {
    "add_field": lambda operation, edit: operation["fields"].append(edit["field"]),
    "remove_field": _remove_field,
    "rename_field": lambda operation, edit: _rename(operation["fields"], edit["field"], edit["to"]),
    "rename_filter": lambda operation, edit: _rename(
        operation["filters"], edit["filter"], edit["to"]
    ),
    "read_only": _read_only,
    "move": lambda operation, edit: operation.update(
        path=operation["path"].replace(edit["from"], edit["to"])
    ),
    "authentication": lambda operation, edit: operation.update(authentication=edit["to"]),
}
