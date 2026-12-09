"""The checked-in vendor coverage matrix is complete against the specification and its inputs."""

import json
import re
from pathlib import Path

import pytest

from kn.supply.coverage import COVERAGE_PATH, CoverageError, check, parameter_id, unclassified
from tests.supply.coverage_support import ROOT, matrix

SPEC = ROOT / "docs/design/spec.md"
TABLE_HEADING = "Vendor information coverage:"
IDENTITY_PROFILES = ROOT / "contracts/core/identity/match-profiles"
SUPPLY_PROFILES = (
    "organization",
    "product_family",
    "product_model",
    "manufacturer_part",
    "orderable_variant",
    "supplier_offer",
    "document_reference",
)
CATALOGUE = ROOT / "domains/microelectronics/seeds/sources.json"


def spec_groups(text: str) -> dict[str, str]:
    """Group label to content text of the specification's coverage table."""
    lines = text.split(TABLE_HEADING, 1)[1].lstrip("\n").splitlines()
    rows: dict[str, str] = {}
    for line in lines[2:]:
        match = re.fullmatch(r"\| (.+?) \| (.+?) \|", line)
        if match is None:
            break
        rows[match.group(1)] = match.group(2)
    return rows


def test_checked_in_matrix_is_complete() -> None:
    coverage = check(ROOT)
    assert coverage.status == "fixed"
    assert len(coverage.attribute_dictionary.rows) == 195


def test_every_specification_group_is_in_the_matrix_with_its_exact_content() -> None:
    expected = spec_groups(SPEC.read_text(encoding="utf-8"))
    assert len(expected) == 11
    assert {group.label: group.spec_content for group in matrix().groups} == expected


def test_spec_table_parser_stops_at_the_table_end() -> None:
    text = f"{TABLE_HEADING}\n\n| Group | Content |\n| --- | --- |\n| A | b, c |\n\nRules:\n| x | y |\n"
    assert spec_groups(text) == {"A": "b, c"}


@pytest.mark.parametrize("profile", SUPPLY_PROFILES)
def test_identity_profile_fields_are_matrix_fields(profile: str) -> None:
    document = json.loads((IDENTITY_PROFILES / f"{profile}.json").read_text(encoding="utf-8"))
    used = {attribute["field_id"] for attribute in document["attributes"]}
    defined = {field.id for group in matrix().groups for field in group.fields}
    assert used <= defined


def test_channel_source_ids_name_catalogue_rows() -> None:
    document = json.loads(CATALOGUE.read_text(encoding="utf-8"))
    known = {record["source_id"] for record in document["records"]}
    named = {source for channel in matrix().channels for source in channel.source_ids}
    assert named and named <= known


def test_every_studied_channel_is_documented_or_records_a_blocker() -> None:
    channels = {channel.id: channel for channel in matrix().channels}
    assert {"microelectronics:C01", "microelectronics:C02", "microelectronics:C03"} <= {
        source for channel in channels.values() for source in channel.source_ids
    }
    assert channels["inventree-1-7-3"].kind == "counterpart_api"
    blocked = {key for key, channel in channels.items() if channel.access == "blocked"}
    assert blocked == {"st-product-pages", "infineon-product-pages"}
    for channel in channels.values():
        assert channel.licence.caching and channel.licence.redistribution


def test_observations_are_marked_as_time_series() -> None:
    fields = {field.id: field for group in matrix().groups for field in group.fields}
    for prefix in ("price.", "stock.", "leadtime."):
        assert all(field.observed for key, field in fields.items() if key.startswith(prefix))
    assert not fields["offer.sku"].observed


def test_parameter_ids_qualify_repeated_dictionary_names() -> None:
    assert parameter_id("ALL", "supply_v_min_max") == "param.supply_v_min_max"
    assert parameter_id("MCU_SOC", "cpu_frequency") == "param.mcu_soc.cpu_frequency"
    rows = matrix().attribute_dictionary.rows
    ids = [row.id for row in rows if row.field == "sample_rate"]
    assert ids == ["param.acoustic.sample_rate", "param.analog.sample_rate"]


def test_coverage_path_is_relative_to_the_project_root() -> None:
    assert not COVERAGE_PATH.is_absolute()
    assert (ROOT / COVERAGE_PATH).is_file()
    assert Path(matrix().attribute_dictionary.proposal).parts[0] == "domains"


DIGIKEY = "digikey-product-information-v4"


def test_a_delivered_vendor_field_missing_from_the_matrix_fails() -> None:
    listed = [
        "Product.ManufacturerProductNumber",
        "Product.ProductVariations.StandardPricing.BreakQuantity",
        "ProductDetails.AccountIdUsed",
        "PricingOptionsForQuantityResponse.MyPricing.UnitPrice",
    ]
    assert unclassified(matrix(), DIGIKEY, listed) == []
    unlisted = ["Product.CarbonFootprint", "PricingOptionsForQuantityResponseV2.Total"]
    assert unclassified(matrix(), DIGIKEY, [*listed, *reversed(unlisted)]) == [
        f"{DIGIKEY}: native field {name} is not classified in the coverage matrix"
        for name in sorted(unlisted)
    ]


def test_a_blocked_or_unknown_channel_classifies_nothing() -> None:
    assert unclassified(matrix(), "st-product-pages", ["partNumber"]) == [
        "st-product-pages: native field partNumber is not classified in the coverage matrix"
    ]
    with pytest.raises(CoverageError, match="no channel unknown-vendor"):
        unclassified(matrix(), "unknown-vendor", [])
