"""Exact unit conversions to one normalized unit per quantity type.

Every factor and offset is an exact decimal, so a conversion never rounds: a result that needs
more digits than a claim stores is refused instead. Symbols are case-sensitive (`mW` is not
`MW`). A conversion rule names the source and target symbols, and `identity` marks a value that
is already in its normalized unit.
"""

from dataclasses import dataclass
from decimal import Decimal

from kn.evidence.values import NumberValue

IDENTITY_RULE = "identity"


@dataclass(frozen=True, slots=True)
class Unit:
    symbol: str
    quantity: str
    normalized: str
    factor: Decimal
    offset: Decimal = Decimal(0)

    @property
    def rule(self) -> str:
        return (
            IDENTITY_RULE
            if self.symbol == self.normalized
            else f"{self.symbol}-to-{self.normalized}"
        )

    def convert(self, number: Decimal) -> NumberValue:
        """The normalized value; ValueError when it does not fit the claim's exact scale."""
        return NumberValue(
            number=number * self.factor + self.offset,
            normalized_unit=self.normalized,
            conversion_rule=self.rule,
        )


def _scale(quantity: str, normalized: str, factors: dict[str, str]) -> dict[str, Unit]:
    return {
        symbol: Unit(symbol, quantity, normalized, Decimal(factor))
        for symbol, factor in factors.items()
    }


UNITS: dict[str, Unit] = {
    **_scale(
        "mass",
        "kg",
        {
            "mg": "0.000001",
            "g": "0.001",
            "kg": "1",
            "t": "1000",
            "lb": "0.45359237",
            "oz": "0.028349523125",
        },
    ),
    **_scale(
        "length",
        "m",
        {
            "nm": "0.000000001",
            "um": "0.000001",
            "mm": "0.001",
            "cm": "0.01",
            "m": "1",
            "km": "1000",
            "in": "0.0254",
            "ft": "0.3048",
            "mi": "1609.344",
            "nmi": "1852",
        },
    ),
    **_scale(
        "time",
        "s",
        {
            "ns": "0.000000001",
            "us": "0.000001",
            "ms": "0.001",
            "s": "1",
            "min": "60",
            "h": "3600",
            "d": "86400",
        },
    ),
    **_scale(
        "frequency",
        "Hz",
        {"Hz": "1", "kHz": "1000", "MHz": "1000000", "GHz": "1000000000"},
    ),
    **_scale(
        "power", "W", {"uW": "0.000001", "mW": "0.001", "W": "1", "kW": "1000", "MW": "1000000"}
    ),
    **_scale(
        "energy", "J", {"J": "1", "kJ": "1000", "MJ": "1000000", "Wh": "3600", "kWh": "3600000"}
    ),
    **_scale("voltage", "V", {"uV": "0.000001", "mV": "0.001", "V": "1", "kV": "1000"}),
    **_scale("current", "A", {"nA": "0.000000001", "uA": "0.000001", "mA": "0.001", "A": "1"}),
    **_scale(
        "pressure",
        "Pa",
        {"Pa": "1", "kPa": "1000", "MPa": "1000000", "bar": "100000", "mbar": "100"},
    ),
    **_scale(
        "data_size",
        "bit",
        {
            "bit": "1",
            "B": "8",
            "kB": "8000",
            "MB": "8000000",
            "GB": "8000000000",
            "KiB": "8192",
            "MiB": "8388608",
            "GiB": "8589934592",
        },
    ),
    **_scale(
        "data_rate",
        "bit/s",
        {"bit/s": "1", "kbit/s": "1000", "Mbit/s": "1000000", "Gbit/s": "1000000000"},
    ),
    **_scale("angle", "deg", {"deg": "1"}),
    "K": Unit("K", "temperature", "K", Decimal(1)),
    "degC": Unit("degC", "temperature", "K", Decimal(1), Decimal("273.15")),
}


def unit(symbol: str) -> Unit | None:
    return UNITS.get(symbol)
