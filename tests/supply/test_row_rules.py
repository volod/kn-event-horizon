"""Each refusal rule of the typed supply rows, and price series across currencies."""

from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from kn.supply.comparison import compare
from kn.supply.declarations import (
    ComplianceDeclaration,
    OrganizationControl,
    TradeDeclaration,
)
from kn.supply.dictionary import load_dictionary
from kn.supply.objects import DocumentReference
from kn.supply.observations import StockReading
from kn.supply.parameters import ParameterObservation, Reading, observe
from kn.supply.series import label
from tests.supply.fixtures import (
    DATASHEET,
    DISTRIBUTOR_SOURCE,
    MAKER,
    PART,
    REEL_OFFER,
    ROOT,
    T0,
    lineage,
    price,
    provenance,
)

STATED = provenance().model_dump()
REFUSED: list[tuple[type[Any], dict[str, Any], str]] = [
    (
        ComplianceDeclaration,
        {"jurisdiction": "EU", "rohs_status": "compliant", "lead_free": True},
        "exactly one value",
    ),
    (ComplianceDeclaration, {"jurisdiction": "EU"}, "exactly one value"),
    (
        ComplianceDeclaration,
        {"jurisdiction": "EU", "rohs_directive": "2015/863", "lead_free": True},
        "directive version qualifies a RoHS status",
    ),
    (ComplianceDeclaration, {"rohs_status": "compliant"}, "declared per jurisdiction"),
    (
        TradeDeclaration,
        {"jurisdiction": "US", "country_of_origin": "DE", "tariff_code": "8542.31"},
        "exactly one value",
    ),
    (TradeDeclaration, {"jurisdiction": "US"}, "exactly one value"),
    (
        OrganizationControl,
        {"subject_kn_id": MAKER, "parent_kn_id": MAKER, "control_type": "direct_parent"},
        "does not control itself",
    ),
    (
        StockReading,
        {"offer_kn_id": REEL_OFFER, "kind": "on_hand", "quantity": 5, "expected_on": "2027-01"},
        "only stock on order",
    ),
]


@pytest.mark.parametrize(("row", "values", "message"), REFUSED)
def test_a_row_outside_its_shape_rules_is_refused(
    row: type[Any], values: dict[str, Any], message: str
) -> None:
    subject = {} if "subject_kn_id" in values or row is StockReading else {"subject_kn_id": PART}
    with pytest.raises(ValidationError, match=message):
        row.model_validate({**STATED, **subject, **values})


def test_a_notice_states_its_identifier_and_kind_together() -> None:
    document = {"kn_id": DATASHEET, "kind": "pcn", "uri": "https://example.com/pcn.pdf"}
    with pytest.raises(ValidationError, match="identifier and its kind together"):
        DocumentReference.model_validate({**document, **lineage(), "notice_id": "PCN-1"})
    stated = {**document, **lineage(), "notice_id": "PCN-1", "notice_kind": "pcn"}
    assert DocumentReference.model_validate(stated).notice_kind == "pcn"


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"normalized_unit": "A"}, "needs the conversion rule"),
        ({"value_typ": None}, "state numbers or a text value"),
        ({"value_text": "low"}, "state numbers or a text value"),
        ({"raw_value": None}, "state a value or a missing reason"),
        ({"missing_reason": "not_disclosed"}, "state a value or a missing reason"),
        ({"raw_value": None, "missing_reason": "not_disclosed"}, "a missing value has no number"),
        ({"raw_value": None, "value_typ": None}, "state a value or a missing reason"),
        ({"subject_version": " "}, "subject_version"),
    ],
)
def test_an_observation_row_keeps_its_value_shape(changes: dict[str, Any], message: str) -> None:
    values = {
        **STATED,
        "subject_kn_id": PART,
        "field_id": "param.energy.active_current",
        "raw_value": "120 uA",
        "qualifier": "declared",
        "value_typ": Decimal("0.00012"),
    }
    with pytest.raises(ValidationError, match=message):
        ParameterObservation.model_validate({**values, **changes})


@pytest.mark.parametrize(
    "changes",
    [
        {"value_min": Decimal(0)},
        {"value_max": Decimal(0)},
        {"value_text": "none"},
        {"unit": "A"},
        {"normalized_unit": "A", "conversion_rule": "identity"},
    ],
    ids=lambda changes: next(iter(changes)),
)
def test_a_missing_value_is_alone_in_its_row(changes: dict[str, Any]) -> None:
    values = {
        **STATED,
        "subject_kn_id": PART,
        "field_id": "param.energy.active_current",
        "missing_reason": "not_disclosed",
        "qualifier": "declared",
    }
    assert ParameterObservation.model_validate(values).missing_reason == "not_disclosed"
    with pytest.raises(ValidationError, match="a missing value has no number"):
        ParameterObservation.model_validate({**values, **changes})


def test_observations_in_different_units_are_not_compared() -> None:
    dictionary = load_dictionary(ROOT)
    reading = {"field_id": "param.supply_v_min_max", "qualifier": "declared", "conditions": {}}
    volts = observe(
        dictionary,
        PART,
        Reading.model_validate(
            {**reading, "raw_value": "3.6 V", "unit": "V", "maximum": Decimal("3.6")}
        ),
        provenance(),
    )
    mismatched = volts.model_copy(update={"normalized_unit": "mV", "conversion_rule": "x"})
    assert compare(volts, mismatched, dictionary).difference == "unit"


def test_a_price_break_in_a_second_currency_is_its_own_series() -> None:
    euro = price()
    dollar = price().model_validate(
        {**price().model_dump(), "currency": "USD", "unit_price": Decimal("4.55")}
    )
    newer = price(at=T0 + timedelta(minutes=30))
    labels = {
        (item.reading.currency, item.reading.observed_at): item.label
        for item in label([euro, dollar, newer], T0 + timedelta(hours=1))
    }
    assert dollar.key not in {euro.key, newer.key}
    assert labels == {
        ("EUR", T0): "superseded",
        ("EUR", T0 + timedelta(minutes=30)): "current",
        ("USD", T0): "current",
    }
    stale = label([dollar], T0 + timedelta(days=8))
    assert [(item.label, item.reading.source_id) for item in stale] == [
        ("stale", DISTRIBUTOR_SOURCE)
    ]
