"""Domain rules that keep conflated space meanings in separate fields."""

from collections.abc import Mapping
from typing import Any

from kn.domains.space.bands import ieee_band, matrix_cell
from kn.domains.space.schema import TABLES
from kn.domains.space.vocab import MATURITY_STAGES

SEPARATE_FIELDS = {
    "launch_event": ("scheduled_time", "actual_time"),
    "spacecraft": ("catalog_status", "operational_status"),
    "tariff_observation": ("recurring_amount", "activation_cost", "equipment_cost"),
    "constellation": ("planned_count", "authorized_count", "observed_count"),
    "spacecraft_model": ("dry_mass_kg", "launch_mass_kg"),
}
MATURITY_INDEX = "maturity_assessment_subject_basis_idx"
# One key with the storage index, so the policy and PostgreSQL refuse the same duplicates.
MATURITY_KEY = dict(next(table for table in TABLES if table.name == "maturity_assessment").unique)[
    MATURITY_INDEX
]


def separate_field_problems() -> list[str]:
    """The contract stores each conflated pair in distinct columns."""
    tables = {table.name: {field.name for field in table.fields} for table in TABLES}
    problems = []
    for table, names in SEPARATE_FIELDS.items():
        missing = [name for name in names if name not in tables.get(table, set())]
        if missing:
            problems.append(f"{table} lacks separate fields {missing}")
        if len(set(names)) != len(names):
            problems.append(f"{table} repeats a separated field")
    problems.extend(_coverage_separation(tables))
    if "commercial" in MATURITY_STAGES:
        problems.append("maturity ladder must not include a commercial stage")
    return problems


def _coverage_separation(tables: dict[str, set[str]]) -> list[str]:
    problems: list[str] = []
    for name, message in (
        ("space_weather_observation", "space weather must not carry coverage fields"),
        ("visibility_statistic", "visibility statistics must not carry coverage fields"),
        ("space_weather_alert", "space weather alerts must not carry coverage fields"),
    ):
        fields = tables.get(name, set())
        if "coverage_kind" in fields or "availability_status" in fields:
            problems.append(message)
    return problems


def assignment_cell(row: Mapping[str, Any]) -> tuple[str, str]:
    """Place one band assignment in exactly one matrix cell, with the derived IEEE band."""
    band, method = ieee_band(
        medium=str(row["medium"]),
        low_hz=row.get("frequency_low_hz"),
        high_hz=row.get("frequency_high_hz"),
        designation=row.get("band_concept"),
    )
    if row.get("ieee_band") not in {None, band}:
        raise ValueError("stored ieee_band differs from the reviewed derivation")
    if row.get("ieee_band_method") not in {None, method}:
        raise ValueError("stored ieee_band_method differs from the reviewed derivation")
    return matrix_cell(str(row["role"]), band)


def maturity_pair_problems(rows: list[Mapping[str, Any]]) -> list[str]:
    """Current and historical-peak assessments of one configuration stay separate rows.

    The key is the storage index's, date included: a later assessment, such as a failed
    replication that lowers `current`, is a new dated reading and never a duplicate.
    """
    seen: dict[tuple[object, ...], object] = {}
    problems = []
    for row in rows:
        if row["stage"] not in MATURITY_STAGES:
            problems.append(f"unknown maturity stage {row['stage']}")
        key = tuple(row[name] for name in MATURITY_KEY)
        if key in seen and seen[key] != row["assessment_id"]:
            problems.append("two assessments share subject, configuration, basis and date")
        seen[key] = row["assessment_id"]
    return problems
