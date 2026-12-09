"""Each completeness rule of the coverage matrix refuses a planted defect."""

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from kn.supply.coverage import CoverageError, check, load, problems
from kn.supply.coverage_model import Coverage
from tests.supply.coverage_support import ROOT, raw

type Raw = dict[str, Any]


def proposal_rows() -> list[tuple[int, str, str]]:
    return [
        (row["row"], row["profile"], row["field"]) for row in raw()["attribute_dictionary"]["rows"]
    ]


def found(document: Raw, rows: list[tuple[int, str, str]] | None = None) -> list[str]:
    return problems(Coverage.model_validate(document), proposal_rows() if rows is None else rows)


def group(document: Raw, group_id: str) -> Raw:
    return next(item for item in document["groups"] if item["id"] == group_id)


def channel(document: Raw, channel_id: str) -> Raw:
    return next(item for item in document["channels"] if item["id"] == channel_id)


def test_the_unmodified_matrix_has_no_problems() -> None:
    assert found(raw()) == []


def test_an_unclassified_group_item_is_refused() -> None:
    document = raw()
    group(document, "organization")["items"].append({"content": "board seats"})
    with pytest.raises(ValidationError, match="field IDs or an exclusion"):
        Coverage.model_validate(document)


def test_an_excluded_item_is_accepted_with_its_reason() -> None:
    document = raw()
    exclusion = {"kind": "no_permitted_source", "reason": "No permitted source publishes it."}
    group(document, "media")["items"].append({"content": "Videos", "exclusion": exclusion})
    assert found(document) == []


@pytest.mark.parametrize(
    "entry",
    [
        {"native": "Product.Unlisted"},
        {"native": "Product.Unlisted", "raw_only": "kept", "excluded": "dropped"},
        {"native": "Product.Unlisted", "mapped": ["part.mpn"], "excluded": "dropped"},
    ],
)
def test_a_channel_field_needs_exactly_one_classification(entry: Raw) -> None:
    document = raw()
    channel(document, "digikey-product-information-v4")["fields"].append(entry)
    with pytest.raises(ValidationError, match="mapped, raw_only or excluded"):
        Coverage.model_validate(document)


@pytest.mark.parametrize("entry", [{"native": [], "excluded": "none"}, {"native": []}])
def test_a_channel_field_names_at_least_one_native_field(entry: Raw) -> None:
    document = raw()
    channel(document, "mouser-search-api")["fields"].append(entry)
    with pytest.raises(ValidationError, match="at least one native field"):
        Coverage.model_validate(document)


def test_a_duplicate_native_field_in_one_channel_is_reported() -> None:
    document = raw()
    fields = channel(document, "mouser-search-api")["fields"]
    fields.append({"native": "MouserPart.Min", "raw_only": "duplicate"})
    assert found(document) == ["mouser-search-api: duplicate native field 'MouserPart.Min'"]


def test_undefined_and_unused_fields_are_reported() -> None:
    document = raw()
    group(document, "organization")["fields"].append(
        {"id": "organization.motto", "class": "organization", "type": "text"}
    )
    channel(document, "mouser-search-api")["fields"][0] = {
        "native": "MouserPart.Availability",
        "mapped": ["stock.text"],
    }
    assert found(document) == [
        "field organization.motto is defined but no group item uses it",
        "mouser-search-api: MouserPart.Availability maps to undefined field stock.text",
    ]


def test_unsourced_notes_follow_the_channel_mappings() -> None:
    document = raw()
    items = group(document, "organization")["items"]
    legal = next(item for item in items if item["content"] == "Legal name")
    legal["unsourced"] = "stale"
    lei = next(item for item in items if item["content"] == "LEI")
    del lei["unsourced"]
    assert found(document) == [
        "organization: 'Legal name': a studied channel maps its fields; remove the stale "
        "unsourced note",
        "organization: 'LEI': no studied channel maps its fields; record why as unsourced",
    ]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (
            {"access": "blocked", "blocker": "unreachable"},
            "a blocked channel, and only one, has no fields",
        ),
        ({"blocker": "reason"}, "only a partial or blocked channel records a blocker"),
        ({"access": "partial"}, "only a partial or blocked channel records a blocker"),
    ],
)
def test_channel_access_needs_matching_evidence(change: Raw, message: str) -> None:
    document = raw()
    channel(document, "sensirion-product-pages").update(change)
    with pytest.raises(ValidationError, match=message):
        Coverage.model_validate(document)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"blocker": None}, "unread terms record a blocker"),
        ({"export_policy": "permitted"}, "unread terms cannot permit export"),
    ],
)
def test_unread_terms_are_blockers_that_never_permit_export(change: Raw, message: str) -> None:
    document = raw()
    licence = channel(document, "mouser-search-api")["licence"]
    licence.update(change)
    if licence["blocker"] is None:
        del licence["blocker"]
    with pytest.raises(ValidationError, match=message):
        Coverage.model_validate(document)


def test_every_proposal_row_needs_a_decision() -> None:
    document = raw()
    document["attribute_dictionary"]["rows"].pop(0)
    rows = [*proposal_rows(), (200, "IP", "tapeout_count")]
    assert found(document, rows) == [
        "proposal row 5 ALL.mpn has no decision",
        "proposal row 200 IP.tapeout_count has no decision",
    ]


def test_a_row_must_name_its_proposal_field_and_qualified_parameter_id() -> None:
    document = raw()
    rows = document["attribute_dictionary"]["rows"]
    rows[7]["field"] = "status"
    rows[11]["id"] = "param.voltage"
    assert found(document) == [
        "dictionary row 12 names ALL.status, not the proposal row",
        "dictionary row 16: parameter id must be param.supply_v_min_max",
    ]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"unit": None}, "a quantity-like value, and only one, names one unit form"),
        ({"units": ["V", "A"]}, "a quantity-like value, and only one, names one unit form"),
        ({"value": "text"}, "a quantity-like value, and only one, names one unit form"),
        ({"x_unit": "A"}, "a curve, and only a curve, names its x-axis unit"),
        ({"value": "curve"}, "a curve, and only a curve, names its x-axis unit"),
        ({"conditions": ["rail", "rail"]}, "condition names repeat"),
        ({"conditions": ["Rail"]}, "String should match pattern"),
        (
            {"unit": None, "unit_rule": "by_modality"},
            "a by_modality unit needs the modality condition",
        ),
        ({"conditions": None}, "a parameter declares id, value and conditions"),
        ({"decision": "domain_observation"}, "only a parameter row declares a typed value"),
        ({"decision": "core"}, "core and organization rows, and only they, map fields"),
    ],
)
def test_a_parameter_row_carries_its_type_unit_and_conditions(change: Raw, message: str) -> None:
    document = raw()
    row = document["attribute_dictionary"]["rows"][11]
    row.update(change)
    for key in [key for key, value in row.items() if value is None]:
        del row[key]
    with pytest.raises(ValidationError, match=message):
        Coverage.model_validate(document)


def test_a_non_ascii_matrix_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "coverage.yaml"
    path.write_text((ROOT / "contracts/core/supply/coverage.yaml").read_text() + "# °C\n")
    with pytest.raises(CoverageError, match="must be ASCII"):
        load(path)


def test_check_reports_every_problem_under_a_project_root(tmp_path: Path) -> None:
    for relative in (
        "contracts/core/supply/coverage.yaml",
        raw()["attribute_dictionary"]["proposal"],
    ):
        target = tmp_path / relative
        target.parent.mkdir(parents=True)
        target.write_bytes((ROOT / relative).read_bytes())
    check(tmp_path)
    matrix_path = tmp_path / "contracts/core/supply/coverage.yaml"
    text = matrix_path.read_text(encoding="ascii")
    matrix_path.write_text(text.replace("{row: 5, profile: ALL", "{row: 4, profile: ALL"))
    with pytest.raises(CoverageError) as raised:
        check(tmp_path)
    assert raised.value.problems == [
        "proposal row 5 ALL.mpn has no decision",
        "dictionary row 4 is not in the proposal",
    ]


def test_cross_references_name_defined_fields_and_owned_decisions() -> None:
    document = raw()
    group(document, "media")["items"][0]["fields"].append("media.caption")
    rows = document["attribute_dictionary"]["rows"]
    rows[0]["maps_to"] = ["part.mpn_text"]
    del document["attribute_dictionary"]["decisions"]["domain_class"]
    assert found(document) == [
        "media: 'Product images and diagrams' names undefined field media.caption",
        "dictionary row 5 maps to undefined field part.mpn_text",
        *[
            f"dictionary row {row}: decision domain_class has no declared owner"
            for row in range(190, 200)
        ],
    ]


@pytest.mark.parametrize(
    ("path", "change", "message"),
    [
        (("groups", 0, "fields", 0), {"type": "enum"}, "an enum field, and only one"),
        (("groups", 0, "fields", 0), {"unit": "m"}, "a quantity field, and only one"),
        (
            ("groups", 0, "items", 0),
            {"fields": [], "exclusion": {"kind": "out_of_scope", "reason": "x"}, "unsourced": "y"},
            "an excluded item has no source note",
        ),
        (("channels", 0, "licence"), {"terms_uri": None}, "read terms name their URI"),
    ],
)
def test_field_item_and_licence_shapes_are_checked(
    path: tuple[str | int, ...], change: Raw, message: str
) -> None:
    document = raw()
    target: Any = document
    for key in path:
        target = target[key]
    target.update(change)
    for key in [key for key, value in target.items() if value is None]:
        del target[key]
    with pytest.raises(ValidationError, match=message):
        Coverage.model_validate(document)


def test_units_resolve_in_the_shared_registry() -> None:
    document = raw()
    physical = group(document, "physical_packaging")
    length = next(item for item in physical["fields"] if item["id"] == "physical.length")
    length["unit"] = "mm"
    rows = document["attribute_dictionary"]["rows"]
    rows[11]["unit"] = "volts"
    curve = next(row for row in rows if row.get("x_unit"))
    curve["x_unit"] = "furlong"
    assert found(document) == [
        "field physical.length: unit mm is not a normalized registry unit",
        "dictionary row 16: unit volts is not in the unit registry",
        f"dictionary row {curve['row']}: unit furlong is not in the unit registry",
    ]
