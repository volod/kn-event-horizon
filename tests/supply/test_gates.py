"""The specification's supply fixtures: identity, packaging, prices, stock, substitutes, origin."""

import json
from datetime import timedelta
from typing import Any

import pytest
from pydantic import ValidationError

from kn.review.model import INTEGER_MAX
from kn.supply.declarations import (
    DeclaredOrigin,
    LifecycleDeclaration,
    TradeDeclaration,
    declared_origin,
)
from kn.supply.objects import Organization, parts_offered
from kn.supply.observations import StockReading, SubstituteRelation
from kn.supply.series import default_freshness, label
from tests.supply.coverage_support import ROOT, matrix
from tests.supply.fixtures import (
    DISTRIBUTOR_SOURCE,
    MAKER,
    OTHER_MAKER,
    OTHER_PART,
    PART,
    REEL,
    T0,
    lineage,
    offers,
    packaging_variants,
    part,
    price,
    provenance,
    stock,
)

PROFILES = ROOT / "contracts/core/identity/match-profiles"


def _profile(name: str) -> dict[str, Any]:
    document: dict[str, Any] = json.loads((PROFILES / f"{name}.json").read_text())
    return document


def test_one_mpn_from_two_manufacturers_is_two_parts() -> None:
    first, second = part(PART, MAKER, "BMI270"), part(OTHER_PART, OTHER_MAKER, "BMI270")
    assert first.identity != second.identity
    assert len({first.identity, second.identity}) == 2
    # Case and surrounding blanks do not make a second part of one manufacturer.
    assert part(OTHER_PART, MAKER, " bmi270 ").identity == first.identity
    assert all("part.manufacturer" in key for key in _profile("manufacturer_part")["blocking_keys"])


def test_packaging_variants_are_one_part_two_variants_and_two_offers() -> None:
    variants, listed = packaging_variants(), offers()
    assert len({variant.kn_id for variant in variants}) == 2
    assert {variant.part_kn_id for variant in variants} == {PART}
    assert len({(offer.supplier_kn_id, offer.sku) for offer in listed}) == 2
    assert parts_offered(listed, variants) == frozenset({PART})


@pytest.mark.parametrize("missing", ["quantity", "currency", "observed_at"])
def test_a_price_break_without_quantity_currency_or_observed_time_is_rejected(
    missing: str,
) -> None:
    payload = price().model_dump()
    del payload[missing]
    with pytest.raises(ValidationError, match=missing):
        type(price()).model_validate(payload)


@pytest.mark.parametrize(
    "changes",
    [
        {"quantity": 0},
        {"currency": "eur"},
        {"unit_price": -1},
        {"observed_at": T0.replace(tzinfo=None)},
        {"unit_price": 1.5},
    ],
)
def test_a_price_break_needs_an_exact_positive_break_and_an_aware_time(
    changes: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError):
        type(price()).model_validate({**price().model_dump(), **changes})


def test_stock_observations_form_a_time_series_with_stale_labels() -> None:
    early, late = stock(1200, T0), stock(900, T0 + timedelta(hours=2))
    ordered = stock(5000, T0, kind="on_order")
    assert early.key != late.key, "a new reading never overwrites an earlier one"
    window = default_freshness(StockReading)
    fresh = label([late, ordered, early], T0 + timedelta(hours=3))
    assert [(item.reading.quantity, item.label) for item in fresh] == [
        (1200, "superseded"),
        (5000, "current"),
        (900, "current"),
    ]
    later = T0 + timedelta(hours=2, seconds=window + 1)
    stale = {item.reading.quantity: item for item in label([early, late], later)}
    assert stale[900].label == "stale" and stale[900].age_seconds == window + 1
    assert stale[1200].label == "superseded"
    own = label([early, late], later, {DISTRIBUTOR_SOURCE: 7 * window})
    assert [item.label for item in own] == ["superseded", "current"]
    # A reading observed or recorded after the as-of time is not yet known.
    assert [item.reading for item in label([early, late], T0 + timedelta(hours=1))] == [early]
    assert label([early], T0 + timedelta(minutes=1)) == ()


def test_a_substitute_relates_two_parts_and_never_merges_them() -> None:
    source = provenance().model_dump()
    relation = SubstituteRelation(
        **source,
        source_part_kn_id=PART,
        target_part_kn_id=OTHER_PART,
        declared_by="distributor",
        kind="drop_in",
    )
    assert relation.TABLE == "substitute_relations"
    assert (relation.source_part_kn_id, relation.target_part_kn_id) == (PART, OTHER_PART)
    with pytest.raises(ValidationError, match="two distinct parts"):
        relation.model_validate({**relation.model_dump(), "target_part_kn_id": PART})
    # No match profile reads substitute fields, so a substitute is never identity evidence.
    for path in PROFILES.glob("*.json"):
        fields = {item["field_id"] for item in json.loads(path.read_text())["attributes"]}
        assert not any(field.startswith("substitute.") for field in fields), path.name


def test_origin_is_declared_per_jurisdiction_and_never_inferred_from_headquarters() -> None:
    headquarters = Organization(
        kn_id=MAKER, name="Example Sensortec GmbH", country="DE", **lineage()
    )
    assert headquarters.country == "DE"
    assert declared_origin([], REEL, "US") == DeclaredOrigin()
    source = provenance().model_dump()
    declared = TradeDeclaration(
        **source, subject_kn_id=REEL, jurisdiction="US", country_of_origin="MY"
    )
    assert declared_origin([declared], REEL, "US").country == "MY"
    assert declared_origin([declared], REEL, "EU") == DeclaredOrigin()
    for assertion in ("derived", "reported", "observed"):
        with pytest.raises(ValidationError, match="never inferred"):
            TradeDeclaration.model_validate({**declared.model_dump(), "assertion_type": assertion})
    rows = {row.field: row for row in matrix().attribute_dictionary.rows}
    assert rows["hq_country"].maps_to == ("organization.country",)
    mapped = {
        field_id
        for channel in matrix().channels
        for entry in channel.fields
        for field_id in entry.mapped
    }
    assert "trade.country_of_origin" not in mapped


@pytest.mark.parametrize("quantity", [INTEGER_MAX + 1, 10**30])
def test_a_quantity_beyond_the_stored_integer_range_is_refused(quantity: int) -> None:
    with pytest.raises(ValidationError, match="less than or equal to"):
        price(quantity=quantity)
    with pytest.raises(ValidationError, match="less than or equal to"):
        stock(quantity, T0)
    assert price(quantity=INTEGER_MAX).quantity == INTEGER_MAX


@pytest.mark.parametrize("assertion", ["declared", "reported", "derived", "observed"])
def test_a_lifecycle_status_is_a_cited_declaration_or_report(assertion: str) -> None:
    values = {"subject_kn_id": PART, "status": "nrnd"}
    stated = provenance(DISTRIBUTOR_SOURCE, assertion=assertion).model_dump()
    if assertion in {"declared", "reported"}:
        assert LifecycleDeclaration.model_validate({**stated, **values}).status == "nrnd"
        return
    with pytest.raises(ValidationError, match="cited declarations"):
        LifecycleDeclaration.model_validate({**stated, **values})
