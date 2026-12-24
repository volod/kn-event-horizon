"""Exact unit conversions to one normalized unit per quantity type.

Every factor and offset is an exact decimal, and `Unit.to_normalized` computes in its own context
that signals any rounding, so a conversion never rounds at any ambient decimal context: a result
that would round, or that needs more digits than a claim stores, is refused instead. Symbols are case-sensitive (`mW` is not
`MW`). A conversion rule names the source and target symbols, and `identity` marks a value that
is already in its normalized unit.
"""

from dataclasses import dataclass
from decimal import MAX_EMAX, MIN_EMIN, Context, Decimal, DecimalException, Inexact, localcontext

from kn.contracts.model import DECIMAL_TEXT_DIGITS
from kn.evidence.values import NumberValue

IDENTITY_RULE = "identity"
# Exact arithmetic only: a result that would round, under- or overflow raises instead. The digit
# bound is the exact decimal text's, so a hostile exponent is refused in bounded memory.
_EXACT = Context(prec=DECIMAL_TEXT_DIGITS, Emax=MAX_EMAX, Emin=MIN_EMIN, traps=[Inexact])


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

    def to_normalized(self, number: Decimal) -> Decimal:
        """`number` in the normalized unit, exactly; ValueError when the result would round."""
        try:
            with localcontext(_EXACT):
                return number * self.factor + self.offset
        except DecimalException as error:
            raise ValueError(f"conversion from {self.symbol} would round") from error

    def convert(self, number: Decimal) -> NumberValue:
        """The normalized value; ValueError when it would round or not fit the claim's scale."""
        return NumberValue(
            number=self.to_normalized(number),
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
            "year": "31557600",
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
        "energy",
        "J",
        {
            "nJ": "0.000000001",
            "uJ": "0.000001",
            "mJ": "0.001",
            "J": "1",
            "kJ": "1000",
            "MJ": "1000000",
            "Wh": "3600",
            "kWh": "3600000",
        },
    ),
    **_scale("voltage", "V", {"uV": "0.000001", "mV": "0.001", "V": "1", "kV": "1000"}),
    **_scale("current", "A", {"nA": "0.000000001", "uA": "0.000001", "mA": "0.001", "A": "1"}),
    **_scale(
        "pressure",
        "Pa",
        {"Pa": "1", "hPa": "100", "kPa": "1000", "MPa": "1000000", "bar": "100000", "mbar": "100"},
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
        {
            "bit/s": "1",
            "kbit/s": "1000",
            "Mbit/s": "1000000",
            "Gbit/s": "1000000000",
            "kB/s": "8000",
            "MB/s": "8000000",
            "GB/s": "8000000000",
        },
    ),
    **_scale("angle", "deg", {"deg": "1"}),
    **_scale("resistance", "ohm", {"mohm": "0.001", "ohm": "1", "kohm": "1000", "Mohm": "1000000"}),
    **_scale(
        "charge", "C", {"pC": "0.000000000001", "nC": "0.000000001", "uC": "0.000001", "C": "1"}
    ),
    **_scale("ratio", "%", {"ppm": "0.0001", "%": "1"}),
    **_scale(
        "magnetic_flux_density",
        "T",
        {"nT": "0.000000001", "uT": "0.000001", "mT": "0.001", "T": "1"},
    ),
    **_scale(
        "acceleration",
        "m/s2",
        {"m/s2": "1", "g0": "9.80665", "mg0": "0.00980665", "ug0": "0.00000980665"},
    ),
    # Degrees per hour keep exact factors: one degree per second is 3600 degrees per hour.
    **_scale("angular_rate", "deg/h", {"deg/h": "1", "deg/s": "3600"}),
    **_scale(
        "sample_rate", "S/s", {"S/s": "1", "kS/s": "1000", "MS/s": "1000000", "GS/s": "1000000000"}
    ),
    **_scale("operation_rate", "OPS", {"OPS": "1", "GOPS": "1000000000", "TOPS": "1000000000000"}),
    **_scale(
        "voltage_noise_density",
        "V/sqrt(Hz)",
        {"nV/sqrt(Hz)": "0.000000001", "uV/sqrt(Hz)": "0.000001"},
    ),
    "K": Unit("K", "temperature", "K", Decimal(1)),
    "mK": Unit("mK", "temperature", "K", Decimal("0.001")),
    "degC": Unit("degC", "temperature", "K", Decimal(1), Decimal("273.15")),
    # Units without an exact factor to another symbol: logarithmic levels, counts and densities
    # that only compare within their own symbol.
    **{
        symbol: Unit(symbol, quantity, symbol, Decimal(1))
        for symbol, quantity in (
            ("dB", "level_ratio"),
            ("dBm", "power_level"),
            ("dB_SPL", "sound_pressure_level"),
            ("dBV/Pa", "acoustic_sensitivity"),
            ("dBFS", "digital_level"),
            ("%FS", "full_scale_ratio"),
            ("%RH", "relative_humidity"),
            ("LSB", "code"),
            ("e-", "electron_count"),
            ("px", "pixel_count"),
            ("fps", "frame_rate"),
            ("lx", "illuminance"),
            ("K/W", "thermal_resistance"),
            ("A/W", "responsivity"),
            ("deg/sqrt(h)", "angle_random_walk"),
            ("m/s/sqrt(h)", "velocity_random_walk"),
            ("ug0/sqrt(Hz)", "acceleration_noise_density"),
            ("deg/s/sqrt(Hz)", "angular_rate_noise_density"),
        )
    },
}


def unit(symbol: str) -> Unit | None:
    return UNITS.get(symbol)
