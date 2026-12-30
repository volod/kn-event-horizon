"""A unit conversion is exact at any decimal context, or it is refused; it never rounds."""

from collections.abc import Iterator
from decimal import Decimal, localcontext
from typing import Any

import pytest

from kn.contracts.model import decimal_text
from kn.engine.mapping.units import UNITS
from kn.engine.mapping.values import typed_value
from kn.evidence.values import NumberValue
from kn.interchange.inventree.imports.wire import wire_value
from kn.interchange.load import load
from kn.interchange.sync.echo import echoes
from kn.quality.project_root import discover_project_root
from kn.supply.dictionary import DictionaryError, load_dictionary
from kn.supply.parameters import ConditionQuantity, ParameterObservation, Reading, observe
from tests.instants import UTC_CLOCK
from tests.supply.fixtures import PART, ROOT, provenance

# Record 0124 F-8: both values become 12345678901234567890.12345679 at 28 digits.
LOW = Decimal("12345678901234567890.123456789012345671")
HIGH = Decimal("12345678901234567890.123456789012345672")
# In kV, a pair whose exact results in V fill the claim scale and differ past the 28th digit.
KILO = (
    Decimal("12345678901234567.890123456789012345"),
    Decimal("12345678901234567.890123456789012346"),
)
# In um, a pair whose exact results in m keep 18 fractional digits.
MICRO = (Decimal("12345678901234567890.123456789012"), Decimal("12345678901234567890.123456789013"))
PRECISIONS = (1, 6, 28, 60)
DICTIONARY = load_dictionary(ROOT)
HEIGHT = load(discover_project_root()).fields_by_id["physical.height"]
HOSTILE = Decimal("1E+999999999")


@pytest.fixture(params=PRECISIONS, ids=lambda prec: f"prec{prec}")
def context(request: pytest.FixtureRequest) -> Iterator[None]:
    with localcontext(prec=request.param):
        yield


def _pair(convert: Any, values: tuple[Decimal, Decimal] = (LOW, HIGH)) -> tuple[Any, Any]:
    low, high = (convert(value) for value in values)
    assert low != high
    return low, high


def _observed(**changes: Any) -> ParameterObservation:
    values: dict[str, Any] = {
        "field_id": "param.supply_v_min_max",
        "raw_value": "stated",
        "qualifier": "declared",
        "unit": "V",
    }
    values.update(changes)
    return observe(DICTIONARY, PART, Reading.model_validate(values), provenance())


@pytest.mark.usefixtures("context")
def test_conversions_are_exact_at_any_precision() -> None:
    def number(symbol: str) -> Any:
        return lambda value: UNITS[symbol].convert(value).number

    assert _pair(number("V")) == (LOW, HIGH)
    assert _pair(number("degC")) == (
        Decimal("12345678901234568163.273456789012345671"),
        Decimal("12345678901234568163.273456789012345672"),
    )
    assert _pair(number("kV"), KILO) == (
        Decimal("12345678901234567890.123456789012345"),
        Decimal("12345678901234567890.123456789012346"),
    )
    assert UNITS["kV"].convert(KILO[0]).conversion_rule == "kV-to-V"
    claimed = _pair(lambda value: typed_value("number", value, language="en", unit=UNITS["V"]))
    assert claimed == (
        NumberValue(number=LOW, normalized_unit="V", conversion_rule="identity"),
        NumberValue(number=HIGH, normalized_unit="V", conversion_rule="identity"),
    )


@pytest.mark.usefixtures("context")
def test_parameter_values_and_keys_stay_distinct() -> None:
    low, high = _pair(lambda value: _observed(minimum=value))
    assert (low.value_min, high.value_min) == (LOW, HIGH)
    assert low.key != high.key
    scaled = _pair(lambda value: _observed(unit="kV", minimum=value).value_min, KILO)
    assert decimal_text(scaled[0]) == "12345678901234567890.123456789012345"
    sized = _pair(
        lambda value: (
            _observed(
                field_id="param.imaging.pixels_active", unit="px", dimensions=(value, Decimal(1))
            ).value_text
        )
    )
    assert sized[0] == f'["{decimal_text(LOW)}","1"]'

    def curve(x: Decimal, y: Decimal) -> str | None:
        return _observed(
            field_id="param.imaging.qe_spectral", unit="%", x_unit="um", points=((x, y),)
        ).value_text

    _pair(lambda value: curve(Decimal(1), value))
    assert _pair(lambda value: curve(value, Decimal(1)), MICRO)[0] == (
        '{"points":[["12345678901234.567890123456789012","1"]],"x_unit":"m"}'
    )
    voltage = _pair(
        lambda value: _observed(
            field_id="param.energy.active_current",
            unit="uA",
            typical=Decimal(1),
            conditions={"supply_voltage": ConditionQuantity(value=value, unit="kV")},
        ).condition("supply_voltage"),
        KILO,
    )
    assert voltage[0] == ("quantity", Decimal("12345678901234567890.123456789012345"), "V")


@pytest.mark.usefixtures("context")
def test_wire_quantities_stay_distinct() -> None:
    assert _pair(lambda value: wire_value(value, HEIGHT, UTC_CLOCK, "m")) == (
        decimal_text(LOW),
        decimal_text(HIGH),
    )
    assert _pair(lambda value: wire_value(value, HEIGHT, UTC_CLOCK, "nm"))[1] == (
        "12345678901.234567890123456789012345672"
    )
    # An echo compares exact numbers: a rounded conversion is not KN's last write.
    written = wire_value(LOW, HEIGHT, UTC_CLOCK, "nm")
    assert echoes(
        written, {"unit": "nm", "value": str(LOW)}, value_kind="decimal", unit="m", scale=None
    )
    assert not echoes(
        written, {"unit": "nm", "value": str(HIGH)}, value_kind="decimal", unit="m", scale=None
    )


@pytest.mark.usefixtures("context")
def test_results_past_the_claim_scale_are_refused() -> None:
    tiny = Decimal("0.000000000000000001")
    assert UNITS["nA"].convert(Decimal(1)).number == Decimal("0.000000001")
    with pytest.raises(ValueError, match="fractional digits"):
        UNITS["nA"].convert(tiny)
    with pytest.raises(ValueError, match="integer digits"):
        UNITS["kV"].convert(LOW)
    with pytest.raises(DictionaryError, match="would round"):
        _observed(unit="mV", minimum=tiny)
    with pytest.raises(DictionaryError, match="would round"):
        _observed(
            field_id="param.energy.active_current",
            unit="uA",
            typical=Decimal(1),
            conditions={"supply_voltage": ConditionQuantity(value=tiny, unit="mV")},
        )


@pytest.mark.usefixtures("context")
def test_hostile_exponents_are_refused_without_rounding() -> None:
    with pytest.raises(ValueError, match="would round"):
        UNITS["degC"].convert(HOSTILE)
    with pytest.raises(ValueError, match="would round"):
        UNITS["degC"].to_normalized(Decimal("-1E+999999999"))
    with pytest.raises(ValueError):
        wire_value(HOSTILE, HEIGHT, UTC_CLOCK, "mm")
    assert not echoes(
        "1", {"unit": "nm", "value": "1E+999999999"}, value_kind="decimal", unit="m", scale=None
    )
