"""The attribute dictionary types parameter readings, their units and conditions."""

from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from kn.supply.comparison import ComparisonProfile, compare, profile
from kn.supply.coverage_model import DictionaryRow
from kn.supply.dictionary import SUPPLY_OWNER, DictionaryError, load_dictionary
from kn.supply.parameters import ConditionQuantity, ParameterObservation, Reading, observe
from tests.supply.fixtures import OTHER_PART, PART, ROOT, provenance

DICTIONARY = load_dictionary(ROOT)


def reading(**changes: Any) -> Reading:
    values: dict[str, Any] = {
        "field_id": "param.energy.active_current",
        "raw_value": "120 uA/MHz",
        "qualifier": "declared",
        "unit": "uA",
        "typical": Decimal(120),
        "conditions": {"supply_voltage": ConditionQuantity(value=Decimal("3.3"), unit="V")},
    }
    values.update(changes)
    return Reading.model_validate(values)


def observed(**changes: Any) -> ParameterObservation:
    return observe(DICTIONARY, PART, reading(**changes), provenance())


def test_the_dictionary_holds_the_supply_owned_parameters() -> None:
    assert len(DICTIONARY) == 119
    assert {item.owner for item in DICTIONARY} == {SUPPLY_OWNER}
    modality = [item.id for item in DICTIONARY if item.by_modality]
    assert len(modality) == 6 and all("modality" in DICTIONARY[key].conditions for key in modality)
    assert DICTIONARY["param.power.output_voltage_current"].quantities == {"voltage", "current"}
    curve = DICTIONARY["param.imaging.qe_spectral"]
    assert curve.x_unit is not None and curve.x_unit.quantity == "length"


def test_a_domain_adds_parameters_and_never_redefines_one() -> None:
    row = {"row": 500, "profile": "EXAMPLE", "decision": "parameter", "conditions": []}
    added = DictionaryRow.model_validate(
        {**row, "field": "gain", "id": "param.example.gain", "value": "quantity", "unit": "dB"}
    )
    extended = DICTIONARY.extend([added], "microelectronics-domain-contracts")
    assert extended["param.example.gain"].owner == "microelectronics-domain-contracts"
    assert len(DICTIONARY) == 119
    clash = added.model_copy(update={"id": "param.supply_v_min_max"})
    with pytest.raises(DictionaryError, match=r"redefines parameter param\.supply_v_min_max"):
        DICTIONARY.extend([clash], "microelectronics-domain-contracts")
    with pytest.raises(DictionaryError, match="unknown attribute dictionary parameter"):
        DICTIONARY["param.example.gain"]


def test_a_reading_keeps_its_original_and_converts_exactly() -> None:
    row = observed(unit="mA", typical=Decimal("0.12")).row()
    assert row["raw_value"] == "120 uA/MHz" and row["unit"] == "mA"
    assert (row["value_typ"], row["normalized_unit"], row["conversion_rule"]) == (
        Decimal("0.00012"),
        "A",
        "mA-to-A",
    )
    assert row["conditions_json"] == '{"supply_voltage":{"unit":"V","value":"3.3"}}'
    assert row["value_min"] is None and row["value_text"] is None


def test_value_types_store_their_shapes() -> None:
    listed = observed(
        field_id="param.mcu_soc.peripherals",
        unit=None,
        typical=None,
        items=("I2C", "SPI"),
        conditions={},
    )
    assert listed.value_text == '["I2C","SPI"]' and listed.normalized_unit is None
    counted = observed(
        field_id="param.fpga.flip_flops", unit=None, typical=Decimal(4096), conditions={}
    )
    assert counted.value_typ == Decimal(4096)
    sized = observed(
        field_id="param.imaging.pixels_active",
        unit="px",
        typical=None,
        dimensions=(Decimal(1920), Decimal(1080)),
        conditions={},
    )
    assert sized.value_text == '["1920","1080"]'
    curve = observed(
        field_id="param.imaging.qe_spectral",
        unit="%",
        typical=None,
        x_unit="um",
        points=((Decimal("0.55"), Decimal(70)),),
        conditions={},
    )
    assert curve.value_text == '{"points":[["0.00000055","70"]],"x_unit":"m"}'


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"conditions": {"humidity": "dry"}}, "undeclared conditions humidity"),
        ({"unit": "V"}, "unit V measures voltage"),
        ({"unit": "amps"}, "unit amps is not in the unit registry"),
        ({"unit": None}, "states its unit"),
        ({"typical": None}, "a quantity value states numbers"),
        ({"typical": None, "text": "low"}, "a quantity value states numbers"),
        ({"unit": "nA", "typical": Decimal("0.000000000001")}, "would round"),
        (
            {"conditions": {"supply_voltage": ConditionQuantity(value=Decimal(3), unit="volt")}},
            "condition unit volt",
        ),
        (
            {
                "field_id": "param.fpga.flip_flops",
                "unit": None,
                "conditions": {},
                "typical": Decimal("1.5"),
            },
            "a count is a whole number",
        ),
        (
            {
                "field_id": "param.mcu_soc.peripherals",
                "conditions": {},
                "typical": None,
                "items": ("SPI",),
            },
            "a list value has no unit",
        ),
        (
            {
                "field_id": "param.mcu_soc.peripherals",
                "unit": None,
                "conditions": {},
                "typical": None,
                "items": ("SPI", "SPI"),
            },
            "list items repeat",
        ),
        (
            {"field_id": "param.sensor.resolution", "unit": "mg0", "conditions": {}},
            "state the sensor modality",
        ),
        (
            {
                "field_id": "param.supply_v_min_max",
                "unit": "V",
                "conditions": {},
                "typical": Decimal(3),
            },
            "a range states a minimum or a maximum",
        ),
        (
            {
                "field_id": "param.imaging.qe_spectral",
                "unit": "%",
                "typical": None,
                "x_unit": "s",
                "points": ((Decimal(1), Decimal(2)),),
                "conditions": {},
            },
            "state the x axis in a unit like nm",
        ),
    ],
)
def test_readings_outside_the_dictionary_rules_are_refused(
    changes: dict[str, Any], message: str
) -> None:
    with pytest.raises(DictionaryError, match=message):
        observed(**changes)


@pytest.mark.parametrize(
    "numbers",
    [
        {"minimum": Decimal(5), "maximum": Decimal(3)},
        {"minimum": Decimal(5), "typical": Decimal(4)},
        {"typical": Decimal(6), "maximum": Decimal(5)},
    ],
)
def test_a_reading_whose_numbers_are_out_of_order_is_refused(numbers: dict[str, Any]) -> None:
    changes = {"field_id": "param.supply_v_min_max", "unit": "V", "conditions": {}}
    with pytest.raises(ValidationError, match="minimum <= typical <= maximum"):
        observed(**changes, **{"typical": None, **numbers})
    assert observed(**changes, typical=None, minimum=Decimal(-1), maximum=Decimal(-1)).value_min


def test_a_modality_selects_any_registry_unit() -> None:
    row = observed(
        field_id="param.sensor.resolution",
        unit="mg0",
        typical=Decimal("0.06"),
        conditions={"modality": "acceleration"},
    )
    assert row.normalized_unit == "m/s2"


def test_typical_and_guaranteed_values_never_share_a_field() -> None:
    with pytest.raises(ValidationError, match="never a typical value"):
        observed(qualifier="absolute_maximum")
    limit = observed(qualifier="absolute_maximum", typical=None, maximum=Decimal(500))
    assert (limit.value_typ, limit.value_max) == (None, Decimal("0.0005"))


MISSING: dict[str, Any] = {"raw_value": None, "unit": None, "typical": None}


def test_two_versions_of_one_product_give_two_rows() -> None:
    first, second, unversioned = (
        observed(subject_version=version) for version in ("Block 1", "Block 2", None)
    )
    assert first.row()["subject_version"] == "Block 1"
    assert len({first.key, second.key, unversioned.key}) == 3
    assert observed(subject_version="Block 1").key == first.key
    for other in (second, unversioned):
        for pair in ((first, other), (other, first)):
            result = compare(*pair, DICTIONARY)
            assert (result.comparable, result.difference) == (False, "version")
    # A version names a state of its own product, so it says nothing about another product.
    rival = observe(DICTIONARY, OTHER_PART, reading(subject_version="Rev C"), provenance())
    assert compare(first, rival, DICTIONARY).comparable


def test_a_missing_value_keeps_its_reason_and_is_never_compared() -> None:
    missing = observed(**MISSING, missing_reason="not_disclosed")
    row = missing.row()
    values = ("raw_value", "value_min", "value_typ", "value_max", "value_text", "normalized_unit")
    assert row["missing_reason"] == "not_disclosed" and not any(row[name] for name in values)
    assert all(row[name] is None for name in values)
    assert missing.key != observed(**MISSING, missing_reason="not_found").key
    # A missing value states no unit, so the unit must not be the difference that refuses it.
    zero = observed(field_id="param.fpga.flip_flops", unit=None, typical=Decimal(0), conditions={})
    absent = observed(
        **MISSING, field_id="param.fpga.flip_flops", conditions={}, missing_reason="not_found"
    )
    for pair in ((zero, absent), (absent, zero), (absent, absent)):
        result = compare(*pair, DICTIONARY)
        assert (result.comparable, result.difference) == (False, "missing_value")


@pytest.mark.parametrize(
    "stated",
    [
        {"raw_value": "0"},
        {"typical": Decimal(0)},
        {"minimum": Decimal(0)},
        {"unit": "uA"},
        {"text": "none"},
        {"items": ("none",)},
        {"x_unit": "nm"},
    ],
    ids=lambda stated: next(iter(stated)),
)
def test_a_reading_with_a_reason_and_a_value_is_refused(stated: dict[str, Any]) -> None:
    with pytest.raises(DictionaryError, match="a missing value states only its reason"):
        observed(**{**MISSING, "missing_reason": "not_disclosed", **stated})


def test_a_reading_without_a_value_gives_a_known_reason() -> None:
    with pytest.raises(ValidationError, match="state a value or a missing reason"):
        observed(raw_value=None)
    with pytest.raises(ValidationError, match="missing_reason"):
        observed(**MISSING, missing_reason="forgotten")
    with pytest.raises(DictionaryError, match="undeclared conditions humidity"):
        observed(**MISSING, missing_reason="not_found", conditions={"humidity": "dry"})


def test_comparison_needs_the_same_parameter_qualifier_unit_and_gate_conditions() -> None:
    base = observed()
    same = observed(
        raw_value="0.12 mA",
        unit="mA",
        typical=Decimal("0.12"),
        conditions={"supply_voltage": ConditionQuantity(value=Decimal(3300), unit="mV")},
    )
    assert compare(base, same, DICTIONARY).comparable
    measured = observed(qualifier="measured")
    assert compare(base, measured, DICTIONARY).difference == "qualifier"
    hotter = observed(conditions={**base.conditions, "temperature": "85C"})
    result = compare(base, hotter, DICTIONARY)
    assert (result.comparable, result.difference, result.detail) == (
        False,
        "condition",
        "temperature",
    )
    narrow = ComparisonProfile(
        profile_id="example.supply-only", gate_conditions=("supply_voltage",)
    )
    assert compare(base, hotter, DICTIONARY, narrow).comparable
    other = observed(field_id="param.energy.sleep_current", conditions={})
    assert compare(base, other, DICTIONARY).difference == "parameter"
    with pytest.raises(DictionaryError, match="gates on undeclared humidity"):
        compare(
            base, same, DICTIONARY, ComparisonProfile(profile_id="x", gate_conditions=("humidity",))
        )
    assert profile("supply.parameter-strict-v1").gate_conditions is None
    with pytest.raises(DictionaryError, match="unknown comparison profile"):
        profile("example.missing")
