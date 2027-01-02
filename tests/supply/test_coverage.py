"""The checked-in vendor coverage matrix is complete against the specification and its inputs."""

import re

from kn.supply.coverage import check, unclassified
from tests.supply.coverage_support import ROOT, matrix

SPEC = ROOT / "docs/design/spec.md"
TABLE_HEADING = "Vendor information coverage:"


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
