"""OpenAPI documents become schema facts that only change when the mapped API changes."""

import json
from pathlib import Path
from typing import Any

import pytest

from kn.interchange.evolution.facts import diff_schemas
from kn.interchange.evolution.facts_model import (
    AdapterProfile,
    ApiField,
    ApiOperation,
    SchemaSnapshot,
)
from kn.interchange.inventree.access_roles import RESOURCE_ROLES
from kn.interchange.inventree.openapi import METADATA, RESOURCES, SchemaError, normalize
from kn.interchange.inventree.snapshots import load_stored, sealed
from tests.interchange.inventree.openapi_builder import Json, document

PROJECT_ROOT = Path(__file__).resolve().parents[3]
RECORDED = PROJECT_ROOT / "tests" / "fixtures" / "inventree" / "openapi-570.json"
# The fixture check refuses these property names, which hold personal data in other fixtures.
WITHHELD = {"email", "phone", "full_name"}


def _operation(snapshot: SchemaSnapshot, resource: str, operation: str) -> ApiOperation:
    found = next(item for item in snapshot.resources if item.resource == resource)
    return next(item for item in found.operations if item.operation == operation)


def _fields(operation: ApiOperation) -> dict[str, ApiField]:
    return {field.name: field for field in operation.fields}


def test_a_list_gives_the_wire_types_of_one_object() -> None:
    listed = _operation(normalize(document()), "company", "list")
    assert (listed.method, listed.path) == ("GET", "/api/company/")
    assert listed.pagination == "limit_offset_required"
    assert listed.authentication == "oauth2(r:add:part r:view:part) | tokenAuth"
    assert [item.name for item in listed.filters] == ["tag_name"]
    fields = _fields(listed)
    assert "duplicate" not in fields, "a response has no write-only field"
    facts = {name: (f.type, f.format, f.nullable, f.enum) for name, f in fields.items()}
    assert facts == {
        "pk": ("integer", None, False, ()),
        "name": ("string", None, False, ()),
        "website": ("string", "uri", False, ()),
        "email": ("string", "email", True, ()),
        "kind": ("string", None, True, ("maker", "shop")),
        "level": ("integer", None, False, ("1", "2")),
        "tags": ("array", "string", False, ()),
    }


def test_read_only_and_required_are_facts_of_a_request() -> None:
    snapshot = normalize(document())
    created = _fields(_operation(snapshot, "company", "create"))
    assert {name for name, field in created.items() if field.read_only} == {"pk", "level"}
    assert {name for name, field in created.items() if field.required_on_create} == {"name"}
    assert "duplicate" in created
    listed = _fields(_operation(snapshot, "company", "list"))
    assert not any(field.read_only or field.required_on_create for field in listed.values())


def test_the_digest_ignores_text_order_and_endpoints_outside_the_exchange() -> None:
    first = document()
    second = document()
    second["components"]["schemas"]["Company"]["properties"]["name"]["description"] = "Firmenname"
    second["components"]["schemas"]["KindEnum"]["enum"].reverse()
    second["paths"] = dict(reversed(second["paths"].items()))
    second["paths"]["/api/plugin/example/"] = {"get": {"responses": {}}}
    assert sealed(normalize(first)).digest == sealed(normalize(second)).digest
    second["components"]["schemas"]["Company"]["properties"]["name"]["type"] = "integer"
    assert sealed(normalize(first)).digest != sealed(normalize(second)).digest


def test_a_moved_endpoint_is_found_by_its_component() -> None:
    moved = document()
    for suffix in ("", "{id}/"):
        call = moved["paths"].pop("/api/company/price-break/" + suffix)
        moved["paths"]["/api/pricing/supplier/" + suffix] = call
    snapshot = normalize(moved)
    assert _operation(snapshot, "supplier_price_break", "list").path == "/api/pricing/supplier/"
    profile = AdapterProfile.model_validate(
        {"operations": [{"resource": "supplier_price_break", "operation": "list"}]}
    )
    report = diff_schemas(normalize(document()), snapshot, profile)
    assert [item.change for item in report.changes] == ["endpoint_moved"]
    assert report.classification == "breaking"


def test_a_removed_endpoint_leaves_the_resource_out() -> None:
    removed = document()
    for suffix in ("", "{id}/"):
        del removed["paths"]["/api/parameter/" + suffix]
    assert "parameter" not in {item.resource for item in normalize(removed).resources}


def test_openapi_3_1_nullable_types_give_the_same_facts() -> None:
    newer = document()
    email = newer["components"]["schemas"]["Company"]["properties"]["email"]
    email["type"] = ["string", "null"]
    del email["nullable"]
    assert normalize(newer) == normalize(document())


def _cycle(value: Json) -> None:
    value["components"]["schemas"]["KindEnum"] = {"$ref": "#/components/schemas/KindEnum"}


def _nested_cycle(value: Json) -> None:
    loop = {"allOf": [{"$ref": "#/components/schemas/KindEnum"}]}
    value["components"]["schemas"]["KindEnum"] = loop


def _without_paths(value: Json) -> None:
    value["paths"] = {}


def _without_component(value: Json) -> None:
    del value["components"]["schemas"]["KindEnum"]


def _text_version(value: Json) -> None:
    value["info"]["version"] = "../570"


@pytest.mark.parametrize(
    "damage", [_cycle, _nested_cycle, _without_paths, _without_component, _text_version]
)
def test_a_malformed_document_is_refused(damage: Any) -> None:
    value = document()
    damage(value)
    with pytest.raises(SchemaError):
        normalize(value)


@pytest.mark.parametrize("value", [None, [], {}, "text", {"info": {}, "paths": []}])
def test_another_json_value_is_refused(value: Any) -> None:
    with pytest.raises(SchemaError):
        normalize(value)


def test_the_recorded_target_schema_gives_the_reviewed_facts() -> None:
    """The fixture is the exchanged part of the target's schema, without text and WITHHELD."""
    recorded = normalize(json.loads(RECORDED.read_text(encoding="ascii")))
    stored = load_stored(PROJECT_ROOT, "570")
    assert stored is not None
    assert {item.resource for item in recorded.resources} == {*RESOURCES, METADATA}
    operations = [
        (resource.resource, operation)
        for resource in stored.resources
        for operation in resource.operations
    ]
    for resource, operation in operations:
        fields = tuple(field for field in operation.fields if field.name not in WITHHELD)
        expected = operation.model_copy(update={"fields": fields})
        assert _operation(recorded, resource, operation.operation) == expected, resource
    assert len(operations) == sum(len(item.operations) for item in recorded.resources)


def test_every_allowlisted_resource_has_schema_facts() -> None:
    covered = RESOURCES.keys() | {"stock"}
    assert RESOURCE_ROLES.keys() <= covered
