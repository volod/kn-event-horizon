"""Reviewed IEEE letter-band placement for `system_band_assignment.ieee_band`.

The derived field belongs to the space model. A known frequency range uses its center, so a
range that crosses a band edge lands in one column; a center outside the reviewed bands is
`unknown`, and the designation never overrides it. Frequencies must be positive. Without a
range the stated designation maps to its IEEE letter band. Optical assignments fill the optical
column.
"""

from collections.abc import Mapping
from decimal import Decimal
from typing import Any

from kn.domains.space.vocab import IEEE_BANDS

# Inclusive lower bound and exclusive upper bound, in hertz. The last radio band includes its top.
RADIO_BANDS: tuple[tuple[str, Decimal, Decimal], ...] = (
    ("HF", Decimal("3000000"), Decimal("30000000")),
    ("VHF", Decimal("30000000"), Decimal("300000000")),
    ("UHF", Decimal("300000000"), Decimal("1000000000")),
    ("L", Decimal("1000000000"), Decimal("2000000000")),
    ("S", Decimal("2000000000"), Decimal("4000000000")),
    ("C", Decimal("4000000000"), Decimal("8000000000")),
    ("X", Decimal("8000000000"), Decimal("12000000000")),
    ("Ku", Decimal("12000000000"), Decimal("18000000000")),
    ("K", Decimal("18000000000"), Decimal("27000000000")),
    ("Ka", Decimal("27000000000"), Decimal("40000000000")),
    ("V", Decimal("40000000000"), Decimal("75000000000")),
    ("W", Decimal("75000000000"), Decimal("110000000000")),
)
DESIGNATIONS = {
    "hf": "HF",
    "vhf": "VHF",
    "uhf": "UHF",
    "l": "L",
    "l-band": "L",
    "s": "S",
    "s-band": "S",
    "c": "C",
    "c-band": "C",
    "x": "X",
    "x-band": "X",
    "ku": "Ku",
    "ku-band": "Ku",
    "k": "K",
    "k-band": "K",
    "ka": "Ka",
    "ka-band": "Ka",
    "v": "V",
    "v-band": "V",
    "w": "W",
    "w-band": "W",
    "optical": "optical",
}
METHOD_CENTER = "center_frequency"
METHOD_DESIGNATION = "stated_designation"
METHOD_OPTICAL = "optical_medium"
METHOD_UNKNOWN = "unknown"


def ieee_band(
    *,
    medium: str,
    low_hz: Decimal | None,
    high_hz: Decimal | None,
    designation: str | None,
) -> tuple[str, str]:
    """Return the IEEE matrix column and the method that placed it."""
    if medium == "optical":
        return "optical", METHOD_OPTICAL
    if low_hz is not None and high_hz is not None:
        if low_hz <= 0:
            raise ValueError("frequency range bounds must be positive")
        if high_hz < low_hz:
            raise ValueError("frequency range high bound is below the low bound")
        # A known range decides alone: a center outside the reviewed bands stays unknown.
        return _from_center((low_hz + high_hz) / 2), METHOD_CENTER
    if designation:
        mapped = DESIGNATIONS.get(designation.strip().casefold())
        if mapped:
            return mapped, METHOD_DESIGNATION
    return "unknown", METHOD_UNKNOWN


def band_columns(row: Mapping[str, Any]) -> dict[str, str]:
    """The derived columns of one band assignment."""
    band, method = ieee_band(
        medium=str(row["medium"]),
        low_hz=row.get("frequency_low_hz"),
        high_hz=row.get("frequency_high_hz"),
        designation=row.get("band_concept"),
    )
    return {"ieee_band": band, "ieee_band_method": method}


def matrix_cell(role: str, band: str) -> tuple[str, str]:
    """One assignment fills exactly one role-by-band cell."""
    if band not in IEEE_BANDS:
        raise ValueError("ieee_band is not a reviewed matrix column")
    return role, band


def _from_center(center: Decimal) -> str:
    last = RADIO_BANDS[-1][0]
    for name, low, high in RADIO_BANDS:
        if low <= center < high or (name == last and center == high):
            return name
    return "unknown"
