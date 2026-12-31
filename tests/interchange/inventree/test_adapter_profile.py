"""The target profile agrees with its snapshot, the contract, the supply matrix and the ledger."""

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from kn.contracts.diagnostics import ContractError
from kn.contracts.document import read_document
from kn.interchange.errors import InterchangeError
from kn.interchange.inventree.openapi import RESOURCES
from kn.interchange.inventree.profile_checks import check_profile
from kn.interchange.inventree.profiles import PROFILES, InventreeProfile, load_profile
from kn.interchange.ledger.model import FieldOwner
from kn.interchange.load import load
from kn.interchange.sync.session import Session
from kn.supply.contract import policies, supply_contract
from kn.supply.coverage import COVERAGE_PATH
from kn.supply.coverage import load as load_coverage
from tests.interchange.inventree.snapshot_edits import ROOT, Json, target, target_profile
from tests.interchange.ledger_fixture import claim

OPENAPI = ROOT / "tests" / "fixtures" / "inventree" / "openapi-570.json"
INSTANCE = "vl-itree"


def _document() -> Json:
    return read_document(ROOT / PROFILES / f"{target_profile().profile_id}.yaml")


def _resource(value: Json, name: str) -> Json:
    return next(item for item in value["resources"] if item["resource"] == name)


def _loss(value: Json, field_id: str) -> Json:
    return next(item for item in value["losses"] if field_id in item["fields"])


def _field(value: Json, resource: str, native: str) -> Json:
    return next(item for item in _resource(value, resource)["fields"] if item["native"] == native)


def _operation(value: Json, resource: str, name: str) -> Json:
    return next(
        item
        for item in value["operations"]
        if (item["resource"], item["operation"]) == (resource, name)
    )


def test_the_target_profile_is_valid() -> None:
    check_profile(target_profile(), target(), load(ROOT))


def _drop_operation(value: Json, resource: str, name: str) -> None:
    value["operations"].remove(_operation(value, resource, name))


type Edit = Callable[[Json], Any]

# One planted mistake for each rule: the edit, the path of the problem, and its rule.
MISTAKES: dict[str, tuple[Edit, str, str]] = {
    "another digest": (
        lambda v: v.update(schema_digest="0" * 64),
        "$/schema_digest",
        "digest",
    ),
    "an unknown operation": (
        lambda v: _operation(v, "tag", "list").update(operation="purge"),
        "$/operations/tag/purge",
        "reference",
    ),
    "an operation twice": (
        lambda v: v["operations"].append(_operation(v, "tag", "list")),
        "$/operations/tag/list",
        "duplicate",
    ),
    "a field that the snapshot lacks": (
        lambda v: _operation(v, "company", "list")["fields"].append("lei"),
        "$/operations/company/list/fields/lei",
        "reference",
    ),
    "a filter that the snapshot lacks": (
        lambda v: _operation(v, "company", "list")["filters"].append("tags"),
        "$/operations/company/list/filters/tags",
        "reference",
    ),
    "a resource without a mapping": (
        lambda v: v["resources"].remove(_resource(v, "tag")),
        "$/resources/tag",
        "coverage",
    ),
    "a resource mapped and excluded": (
        lambda v: v["excluded"].append({"resource": "tag", "reason": "x"}),
        "$/resources/tag",
        "duplicate",
    ),
    "a snapshot resource left out": (
        lambda v: v["excluded"].pop(),
        "$/resources/stock_location",
        "coverage",
    ),
    "no list operation": (
        lambda v: _drop_operation(v, "tag", "list"),
        "$/resources/tag",
        "operation",
    ),
    "another endpoint": (
        lambda v: _resource(v, "tag").update(endpoint="/api/tags/"),
        "$/resources/tag/endpoint",
        "endpoint",
    ),
    "a listed field without a reason": (
        lambda v: _resource(v, "company")["unmapped"].pop(),
        "$/resources/company/link",
        "coverage",
    ),
    "a field mapped and unmapped": (
        lambda v: _resource(v, "company")["unmapped"][0]["native"].append("name"),
        "$/resources/company/name",
        "duplicate",
    ),
    "a declared field marked as undeclared": (
        lambda v: _field(v, "company", "name").update(declared=False),
        "$/resources/company/name",
        "declared",
    ),
    "an undeclared field taken as declared": (
        lambda v: _resource(v, "supplier_part")["derived"][0]["fields"][0].update(declared=True),
        "$/resources/supplier_part/available",
        "declared",
    ),
    "a cursor that the server cannot order by": (
        lambda v: _resource(v, "supplier_price_break").update(
            cursor={"strategy": "updated_descending", "field": "updated"}
        ),
        "$/resources/supplier_price_break/cursor",
        "cursor",
    ),
    "a subject type that the snapshot lacks": (
        lambda v: _resource(v, "parameter")["subject"]["types"].update(part="part"),
        "$/resources/parameter/subject",
        "enum",
    ),
    "a capability without its operation": (
        lambda v: _drop_operation(v, "company", "update"),
        "$/resources/company/capabilities/update",
        "operation",
    ),
    "an operation without its capability": (
        lambda v: _resource(v, "company")["capabilities"].update(create=False),
        "$/resources/company/capabilities/create",
        "operation",
    ),
    "an update of the owner's field": (
        lambda v: _operation(v, "supplier_part", "update")["fields"].append("primary"),
        "$/resources/supplier_part/capabilities/update/primary",
        "ownership",
    ),
    "an owned field that no call writes": (
        lambda v: _operation(v, "company", "update")["fields"].remove("tax_id"),
        "$/resources/company/capabilities/update/tax_id",
        "ownership",
    ),
    "a read-only field that KN owns": (
        lambda v: _field(v, "supplier_price_break", "updated").update(owner="kn"),
        "$/resources/supplier_price_break/capabilities/create/updated",
        "read_only",
    ),
    "a create call without a required field": (
        lambda v: _resource(v, "company")["unmapped"][0].update(on_create=False),
        "$/resources/company/capabilities/create/currency",
        "required",
    ),
    "a metadata binding without the metadata call": (
        lambda v: _drop_operation(v, "metadata", "update"),
        "$/resources/company/binding",
        "operation",
    ),
    "an unknown class": (
        lambda v: _resource(v, "company").update(classes=["core.company"]),
        "$/resources/company/classes",
        "reference",
    ),
    "a field of another class": (
        lambda v: _field(v, "company", "name").update(field_id="part.mpn"),
        "$/resources/company/name",
        "reference",
    ),
    "a value that the enum lacks": (
        lambda v: _field(v, "company", "is_supplier").update(values=["supplier"]),
        "$/resources/company/is_supplier",
        "enum",
    ),
    "a scale for text": (
        lambda v: _field(v, "company", "name").update(scale=2),
        "$/resources/company/name",
        "scale",
    ),
    "a constant outside the enum": (
        lambda v: _resource(v, "supplier_price_break").update(
            constants={"price.customer_class": "public"}
        ),
        "$/resources/supplier_price_break/constants/price.customer_class",
        "constant",
    ),
    "a derived record that KN owns": (
        lambda v: _resource(v, "supplier_part")["derived"][0]["fields"][0].update(owner="kn"),
        "$/resources/supplier_part/derived",
        "ownership",
    ),
    "a parameter for a field of another class": (
        lambda v: _resource(v, "company")["parameters"].append("part.gtin"),
        "$/resources/company/part.gtin",
        "reference",
    ),
    "a field kept in two places": (
        lambda v: _resource(v, "company")["parameters"].append("organization.name"),
        "$/resources/company/organization.name",
        "duplicate",
    ),
    "parameters on a resource that has none": (
        lambda v: _resource(v, "parameter")["subject"]["types"].pop("company"),
        "$/resources/company/parameters",
        "reference",
    ),
    "two owners of one field": (
        lambda v: _field(v, "company", "is_supplier").update(owner="counterpart"),
        "$/resources/company/is_supplier",
        "ownership",
    ),
    "a KN ID without its resource": (
        lambda v: _field(v, "manufacturer_part", "manufacturer").pop("reference"),
        "$/resources/manufacturer_part/manufacturer",
        "reference",
    ),
    "a reference to a resource without bindings": (
        lambda v: _field(v, "manufacturer_part", "manufacturer").update(reference="tag"),
        "$/resources/manufacturer_part/manufacturer",
        "reference",
    ),
    "a reference through a field that is no KN ID": (
        lambda v: _field(v, "supplier_part", "manufacturer_part").update(via="part.mpn"),
        "$/resources/supplier_part/manufacturer_part",
        "reference",
    ),
    "a subject that is not mapped": (
        lambda v: _resource(v, "supplier_price_break")["subject"].update(resource="order"),
        "$/resources/supplier_price_break/subject",
        "reference",
    ),
    "a supply field without a carrier or a loss": (
        lambda v: v["losses"].pop(),
        "$/losses/trade.country_of_origin",
        "coverage",
    ),
    "a loss of a mapped field": (
        lambda v: v["losses"][0]["fields"].append("part.mpn"),
        "$/losses/part.mpn",
        "loss",
    ),
    "a mapped field with a loss that is not partial": (
        lambda v: _loss(v, "parameter.native_name").pop("partial"),
        "$/losses/parameter.native_name",
        "loss",
    ),
    "a partial loss of a field without a carrier": (
        lambda v: _loss(v, "organization.domain").update(partial=True),
        "$/losses/organization.domain",
        "loss",
    ),
    "a loss of an unknown field": (
        lambda v: v["losses"][0]["fields"].append("family.colour"),
        "$/losses/family.colour",
        "loss",
    ),
}


@pytest.mark.parametrize("name", MISTAKES)
def test_each_planted_mistake_is_reported(name: str) -> None:
    edit, path, rule = MISTAKES[name]
    value = _document()
    edit(value)
    with pytest.raises(InterchangeError) as error:
        check_profile(InventreeProfile.model_validate(value), target(), load(ROOT))
    assert (path, rule) in {(item.path, item.rule) for item in error.value.diagnostics}


@pytest.mark.parametrize(
    ("resource", "edit"),
    [
        ("company", {"classes": []}),
        ("company", {"model": None}),
        ("company", {"binding": "ledger"}),
        ("tag", {"binding": "ledger"}),
        ("tag", {"cursor": {"strategy": "full_listing", "field": "updated"}}),
        ("supplier_price_break", {"metadata": ["price.tax_basis"]}),
        ("supplier_price_break", {"subject": {"native": "part"}}),
        ("parameter", {"subject": {"native": "model_id", "type_native": "model_type"}}),
        ("company", {"colour": "red"}),
    ],
)
def test_an_inconsistent_mapping_is_refused_when_loaded(
    tmp_path: Path, resource: str, edit: Json
) -> None:
    value = _document()
    _resource(value, resource).update(edit)
    path = tmp_path / f"{value['profile_id']}.yaml"
    path.write_text(yaml.safe_dump(value), encoding="ascii")
    with pytest.raises(ContractError) as error:
        load_profile(path)
    # The location names the resource, so a long profile can be repaired.
    assert error.value.path.startswith("$/resources/")


def _channel() -> dict[str, set[str]]:
    """The field IDs that the supply matrix gives to each native field of InvenTree."""
    coverage = load_coverage(ROOT / COVERAGE_PATH)
    channel = next(item for item in coverage.channels if item.kind == "counterpart_api")
    return {native: set(item.mapped) for item in channel.fields for native in item.natives}


def test_the_profile_agrees_with_the_supply_matrix() -> None:
    """The matrix classified every InvenTree field. The profile never maps one to another field."""
    channel = _channel()
    for resource in target_profile().resources:
        component = RESOURCES[resource.resource].component.replace("Category", "PartCategory")
        constants = {*resource.constants, *(k for item in resource.derived for k in item.constants)}
        natives = {item.native for item in resource.mappings}
        for native in natives:
            mapped = {item.field_id for item in resource.mappings if item.native == native}
            assert mapped <= channel[f"{component}.{native}"] <= mapped | constants, native


def test_a_parameter_never_holds_a_set_of_values() -> None:
    """InvenTree keeps one parameter for each object and template."""
    contract = supply_contract()
    kept = {field_id for item in target_profile().resources for field_id in item.parameters}
    declared = policies(contract)
    assert kept
    for field_id in kept:
        assert declared[field_id].mode != "accumulate", field_id


def test_a_declared_scale_is_the_scale_of_the_api() -> None:
    schemas = json.loads(OPENAPI.read_text(encoding="ascii"))["components"]["schemas"]
    scales = {
        (resource.resource, item.native): item.scale
        for resource in target_profile().resources
        for item in resource.mappings
    }
    found = {}
    for resource, path in RESOURCES.items():
        for native, schema in schemas.get(path.component, {}).get("properties", {}).items():
            if schema.get("format") == "decimal" and (resource, native) in scales:
                digits = re.search(r"\{0,(\d+)\}\)\?\$$", schema["pattern"])
                assert digits is not None
                found[resource, native] = int(digits[1])
    assert found == {key: scale for key, scale in scales.items() if scale is not None}
    assert found == {("supplier_price_break", "price"): 6}


def test_the_ledger_accepts_every_default_owner(tmp_path: Path) -> None:
    owners = target_profile().field_owners(INSTANCE, "owner_private")
    session = Session(tmp_path, INSTANCE, load(ROOT), claim("sync"))
    for owner in owners:
        session.own(owner)
    assert session.rows().owners == owners
    by_key = {(item.resource, item.field_id): item.owner for item in owners}
    assert by_key["manufacturer_part", "part.mpn"] == "kn"
    assert by_key["supplier_price_break", "price.observed_at"] == "counterpart"
    assert by_key["manufacturer_part", "physical.length"] == "kn"
    assert by_key["attachment", "document.sha256"] == "kn"
    # The owner's internal part and the availability of an offer have no row to write by.
    assert not {"part", "tag", "part_category"} & {item.resource for item in owners}
    assert not any(isinstance(i, FieldOwner) and i.field_id.startswith("stock.") for i in owners)


def test_categories_and_tags_are_semantic_reads() -> None:
    profile = target_profile()
    part = profile.resource("part")
    category = profile.resource("part_category")
    tag = profile.resource("tag")
    offer = profile.resource("supplier_part")
    assert part is not None and category is not None and tag is not None and offer is not None
    assert part.semantic == ("category", "tags")
    assert category.semantic == (
        "name",
        "description",
        "parent",
        "level",
        "pathstring",
        "structural",
    )
    assert tag.semantic == ("name", "slug")
    assert offer.semantic == ("tags",)
    unmapped = {
        name for resource in profile.resources for item in resource.unmapped for name in item.native
    }
    assert "category" not in unmapped
    assert not any(
        item.resource in {"part_category", "tag"} and item.unmapped for item in profile.resources
    )


def test_the_profile_marks_what_a_schema_diff_cannot_check() -> None:
    assert target_profile().undeclared == (
        "supplier_part.available",
        "supplier_part.availability_updated",
    )
