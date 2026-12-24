"""Space domain policies keep conflated meanings in separate fields and matrix cells."""

from decimal import Decimal

import pytest

from kn.domains.space.bands import ieee_band, matrix_cell
from kn.domains.space.fixtures import one_of_each
from kn.domains.space.mappings import IMPORT_WRITES_CANONICAL, SATCOM_MAPPINGS, mapping_for
from kn.domains.space.policies import (
    assignment_cell,
    maturity_pair_problems,
    separate_field_problems,
)
from kn.domains.space.vocab import MATURITY_STAGES


def test_separate_field_rules_hold_and_the_maturity_ladder_has_no_commercial_stage() -> None:
    assert separate_field_problems() == []
    assert "commercial" not in MATURITY_STAGES
    assert MATURITY_STAGES == (
        "simulation",
        "bench",
        "field",
        "orbital_demonstration",
        "repeat_operation",
    )


def test_ieee_band_uses_center_frequency_then_stated_designation() -> None:
    band, method = ieee_band(
        medium="radio",
        low_hz=Decimal("14000000000"),
        high_hz=Decimal("14500000000"),
        designation="Ka",
    )
    assert (band, method) == ("Ku", "center_frequency")
    crossed, crossed_method = ieee_band(
        medium="radio",
        low_hz=Decimal("11700000000"),
        high_hz=Decimal("12700000000"),
        designation="X",
    )
    assert (crossed, crossed_method) == ("Ku", "center_frequency")
    designated, designated_method = ieee_band(
        medium="radio", low_hz=None, high_hz=None, designation="Ka-band"
    )
    assert (designated, designated_method) == ("Ka", "stated_designation")
    optical, optical_method = ieee_band(
        medium="optical", low_hz=None, high_hz=None, designation=None
    )
    assert (optical, optical_method) == ("optical", "optical_medium")


def test_one_assignment_fills_exactly_one_matrix_cell() -> None:
    row = next(item for name, item in one_of_each() if name == "system_band_assignment")
    assert assignment_cell(row) == ("user_terminal", "Ku")
    assert matrix_cell("gateway", "Ka") == ("gateway", "Ka")
    with pytest.raises(ValueError, match="reviewed matrix column"):
        matrix_cell("gateway", "Ku-band")
    drifted = dict(row)
    drifted["ieee_band"] = "Ka"
    with pytest.raises(ValueError, match="ieee_band"):
        assignment_cell(drifted)


def test_current_and_historical_peak_maturity_stay_separate_rows() -> None:
    current = {
        "assessment_id": "a1",
        "subject_kn_id": "svc",
        "configuration": "rev-a",
        "stage": "bench",
        "basis": "current",
        "assessed_on": "2026-01",
    }
    peak = {**current, "assessment_id": "a2", "basis": "historical_peak", "stage": "field"}
    assert maturity_pair_problems([current, peak]) == []
    duplicate = {**current, "assessment_id": "a3"}
    assert maturity_pair_problems([current, duplicate]) == [
        "two assessments share subject, configuration, basis and date"
    ]
    commercial = {**current, "stage": "commercial"}
    assert maturity_pair_problems([commercial]) == ["unknown maturity stage commercial"]


def test_a_failed_replication_adds_a_later_current_row_and_keeps_the_peak() -> None:
    """The storage key includes the date: a later reassessment is a new reading, not a twin."""
    field_peak = {
        "assessment_id": "a1",
        "subject_kn_id": "svc",
        "configuration": "rev-a",
        "stage": "field",
        "basis": "historical_peak",
        "assessed_on": "2026-01",
    }
    field_current = {**field_peak, "assessment_id": "a2", "basis": "current"}
    lowered = {**field_current, "assessment_id": "a3", "stage": "bench", "assessed_on": "2026-03"}
    assert maturity_pair_problems([field_peak, field_current, lowered]) == []


def test_band_placement_refuses_non_positive_frequencies() -> None:
    for low, high in (("-14000000000", "-13000000000"), ("0", "0"), ("0", "14000000000")):
        with pytest.raises(ValueError, match="positive"):
            ieee_band(medium="radio", low_hz=Decimal(low), high_hz=Decimal(high), designation="Ku")


def test_a_known_range_outside_the_reviewed_bands_stays_unknown() -> None:
    """A known range decides by its center; the stated designation never overrides it."""
    d_band = ieee_band(
        medium="radio",
        low_hz=Decimal("130000000000"),
        high_hz=Decimal("174800000000"),
        designation="W",
    )
    medium_frequency = ieee_band(
        medium="radio", low_hz=Decimal("1000000"), high_hz=Decimal("2000000"), designation="HF"
    )
    assert d_band == ("unknown", "center_frequency")
    assert medium_frequency == ("unknown", "center_frequency")
    top = ieee_band(
        medium="radio",
        low_hz=Decimal("110000000000"),
        high_hz=Decimal("110000000000"),
        designation=None,
    )
    assert top == ("W", "center_frequency")


def test_satcom_mappings_are_extension_points_and_do_not_write_canonical_rows() -> None:
    assert IMPORT_WRITES_CANONICAL is False
    mapping = mapping_for("spacecraft_models")
    assert mapping.canonical_tables == ("spacecraft_model", "spacecraft")
    assert {item.source_table for item in SATCOM_MAPPINGS} >= {
        "organizations",
        "spacecraft_models",
        "terminal_models",
        "financial_observations",
        "evidence_claims",
        "parameter_gaps",
    }
