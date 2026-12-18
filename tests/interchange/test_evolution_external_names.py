"""Schema facts whose field IDs are wire names, as a captured OpenAPI schema gives them."""

from typing import Any

from kn.interchange.evolution.facts import diff_schemas
from kn.interchange.evolution.facts_model import AdapterProfile, ApiField, ApiFilter, SchemaSnapshot

_PROFILE = AdapterProfile.model_validate(
    {
        "operations": [
            {"resource": "part", "operation": "list", "fields": ["name"], "filters": ["ordering"]},
            {"resource": "part", "operation": "create", "fields": ["name"]},
        ]
    }
)


def _field(name: str, **facts: object) -> dict[str, object]:
    return {"name": name, "type": "string", **facts}


def _snapshot(
    listed: list[dict[str, object]],
    created: list[dict[str, object]],
    ordering: dict[str, object] | None = None,
) -> SchemaSnapshot:
    """A part resource beside a company resource that shares the field names."""
    company = [_field("name"), _field("units")]
    part: list[dict[str, Any]] = [
        {
            "operation": "list",
            "method": "GET",
            "path": "/api/part/",
            "fields": listed,
            "filters": [ordering or {"name": "ordering", "enum": ["name", "updated"]}],
        },
        {"operation": "create", "method": "POST", "path": "/api/part/", "fields": created},
    ]
    other = {"operation": "list", "method": "GET", "path": "/api/company/", "fields": company}
    return SchemaSnapshot.model_validate(
        {
            "api_version": "570",
            "resources": [
                {"resource": "company", "operations": [other]},
                {"resource": "part", "operations": part},
            ],
        }
    )


def _changes(after: SchemaSnapshot) -> list[tuple[str, str]]:
    before = _snapshot([_field("name"), _field("units")], [_field("name"), _field("units")])
    return [(item.key, item.change) for item in diff_schemas(before, after, _PROFILE).changes]


def test_a_removed_field_is_not_moved_to_a_resource_that_always_had_the_name() -> None:
    after = _snapshot([_field("units")], [_field("name"), _field("units")])
    assert _changes(after) == [("part.list.name", "field_removed")]


def test_a_new_required_field_is_found_when_another_resource_has_the_name() -> None:
    before = _snapshot([_field("name")], [_field("name")])
    after = _snapshot([_field("name")], [_field("name"), _field("units", required_on_create=True)])
    report = diff_schemas(before, after, _PROFILE)
    assert [(item.key, item.change) for item in report.changes] == [
        ("part.create.units", "required_on_create")
    ]
    assert report.classification == "compatible_with_review"


def test_an_unmapped_field_that_becomes_required_on_create_needs_review() -> None:
    after = _snapshot(
        [_field("name"), _field("units")],
        [_field("name"), _field("units", required_on_create=True)],
    )
    assert _changes(after) == [("part.create.units", "required_on_create")]


def test_a_mapped_filter_that_loses_a_value_or_changes_type_is_breaking() -> None:
    fields = [_field("name"), _field("units")]
    narrowed = _snapshot(fields, fields, {"name": "ordering", "enum": ["name"]})
    assert _changes(narrowed) == [("part.list.filter.ordering", "enum_narrowed")]
    retyped = _snapshot(
        fields, fields, {"name": "ordering", "type": "integer", "enum": ["name", "updated"]}
    )
    assert _changes(retyped) == [("part.list.filter.ordering", "filter_retyped")]
    widened = _snapshot(fields, fields, {"name": "ordering", "enum": ["name", "updated", "units"]})
    assert _changes(widened) == []


def test_a_field_or_filter_without_an_id_takes_its_name_however_it_is_built() -> None:
    assert ApiField(name="units", type="string").id == "units"
    assert ApiFilter(name="search").id == "search"
    assert ApiField.model_validate({"name": "units", "type": "string"}).id == "units"
    assert ApiField(name="units", type="string", id="stable").id == "stable"


def test_a_new_field_that_every_response_has_needs_no_review() -> None:
    listed = [_field("name"), _field("units"), _field("count", required=True)]
    assert _changes(_snapshot(listed, [_field("name"), _field("units")])) == []
