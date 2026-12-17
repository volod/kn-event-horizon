"""The classifier over edited copies of the reviewed target snapshot.

`cases` are the API changes that InvenTree documents
(docs/design/integrations/inventree.md#diff-classifier-fixtures), each with its own small profile.
`planted` are changes of the target that the checked-in profile must notice.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from kn.interchange.evolution.facts import diff_schemas
from kn.interchange.evolution.facts_model import AdapterProfile, SchemaSnapshot
from kn.interchange.inventree.openapi import METADATA
from kn.interchange.inventree.profiles import InventreeProfile, load_profiles
from kn.interchange.inventree.release import load_release
from kn.interchange.inventree.snapshots import load_stored, sealed

ROOT = Path(__file__).resolve().parents[3]
CHANGES = json.loads(
    (ROOT / "tests" / "fixtures" / "inventree" / "schema-changes.json").read_text(encoding="ascii")
)
TARGET = str(load_release(ROOT).api_version)

Json = dict[str, Any]


def _target() -> SchemaSnapshot:
    snapshot = load_stored(ROOT, TARGET)
    assert snapshot is not None, "the target release has a reviewed snapshot"
    return snapshot


def _profile() -> InventreeProfile:
    profile = next(item for item in load_profiles(ROOT) if item.covers(_target()))
    return profile


def _edited(edits: list[Json]) -> SchemaSnapshot:
    value = _target().model_dump(mode="json")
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


def _name(case: Json) -> str:
    return str(case["name"])


@pytest.mark.parametrize("case", CHANGES["cases"], ids=_name)
def test_a_documented_change_has_its_declared_class(case: Json) -> None:
    profile = AdapterProfile.model_validate({"operations": case["maps"]})
    report = diff_schemas(_edited(case["before"]), _edited(case["after"]), profile)
    assert [[item.key, item.change] for item in report.changes] == case["changes"]
    assert report.classification == case["classification"]


@pytest.mark.parametrize("case", CHANGES["planted"], ids=_name)
def test_the_target_profile_notices_a_planted_change(case: Json) -> None:
    after = _edited(case["after"])
    assert after.digest != _target().digest
    report = diff_schemas(_target(), after, _profile())
    assert [[item.key, item.change] for item in report.changes] == case["changes"]
    assert report.classification == case["classification"]


def test_every_mapped_name_is_in_the_reviewed_snapshot() -> None:
    """A name the snapshot lacks would never be compared."""
    operations = {
        (resource.resource, operation.operation): operation
        for resource in _target().resources
        for operation in resource.operations
    }
    for mapped in _profile().operations:
        operation = operations[mapped.resource, mapped.operation]
        assert set(mapped.fields) <= {field.name for field in operation.fields}, mapped
        assert set(mapped.filters) <= {item.name for item in operation.filters}, mapped
        assert mapped.fields or mapped.resource == METADATA, mapped


def test_the_target_profile_writes_no_read_only_field_except_the_key() -> None:
    written = {
        (mapped.resource, field.name)
        for mapped in _profile().operations
        for resource in _target().resources
        if resource.resource == mapped.resource
        for operation in resource.operations
        if operation.operation == mapped.operation
        for field in operation.fields
        if field.read_only and field.name in mapped.fields
    }
    assert {name for _, name in written} <= {"pk", "availability_updated"}
