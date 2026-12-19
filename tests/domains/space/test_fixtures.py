"""Canonical fixtures keep the real SATCOM mixture's distinct meanings."""

import json
from pathlib import Path

from kn.domains.space.fixtures import one_of_each
from kn.domains.space.schema import TABLES
from kn.domains.space.vocab import FINANCIAL_BASES, MASS_BASES, MISSING, QUALIFIERS

ROOT = Path(__file__).resolve().parents[3]
SAMPLE = json.loads((ROOT / "tests/domains/space/satcom/real_sample.json").read_text("ascii"))


def test_one_fixture_row_covers_every_canonical_table() -> None:
    rows = one_of_each()
    assert [name for name, _ in rows] == [table.name for table in TABLES]
    by_name = {table.name: table for table in TABLES}
    for name, row in rows:
        table = by_name[name]
        assert set(row) == {field.name for field in table.fields}
        for field in table.fields:
            value = row[field.name]
            if field.required:
                assert value is not None, f"{name}.{field.name}"
            if field.enum and value is not None:
                assert value in field.enum, f"{name}.{field.name}"


def _fields(table: str) -> set[str]:
    return {field.name for item in TABLES if item.name == table for field in item.fields}


def test_satcom_spacecraft_models_keep_catalog_ids_off_the_canonical_model() -> None:
    models = SAMPLE["tables"]["spacecraft_models"]["rows"]
    assert any(row["norad_id"] and row["cospar_id"] and row["name"] for row in models)
    assert any(row["dry_mass_kg"] and row["launch_mass_kg"] for row in models)
    assert "norad_id" not in _fields("spacecraft_model")
    assert "norad_id" in _fields("spacecraft")
    assert {"dry_mass_kg", "launch_mass_kg"} <= _fields("spacecraft_model")


def test_satcom_terminal_mass_bases_and_claim_qualifiers_are_representable() -> None:
    terminals = SAMPLE["tables"]["terminal_models"]["rows"]
    mass_headers = [
        header
        for header in SAMPLE["tables"]["terminal_models"]["headers"]
        if header.startswith("mass_") and header.endswith("_kg")
    ]
    assert mass_headers
    assert any(any(row[header] for header in mass_headers) for row in terminals)
    assert {
        "antenna",
        "with_mount",
        "device_with_battery",
        "idu",
        "psu",
        "with_mount_cable",
        "installed",
        "packaged",
        "unspecified",
    } <= set(MASS_BASES)
    claims = SAMPLE["tables"]["evidence_claims"]["rows"]
    assert {row["qualifier"] for row in claims if row["qualifier"]} <= set(QUALIFIERS)
    finance = SAMPLE["tables"]["financial_observations"]["rows"]
    assert {row["basis"] for row in finance} <= set(FINANCIAL_BASES)
    gaps = SAMPLE["tables"]["parameter_gaps"]["rows"]
    assert {row["null_reason"] for row in gaps} <= set(MISSING)


def test_fixture_rows_keep_planned_actual_status_and_tariff_amounts_apart() -> None:
    fixtures = dict(one_of_each())
    launch = fixtures["launch_event"]
    assert launch["scheduled_precision"] != launch["actual_precision"]
    craft = fixtures["spacecraft"]
    assert craft["catalog_status"] != craft["operational_status"]
    tariff = fixtures["tariff_observation"]
    assert tariff["recurring_amount"] != tariff["activation_cost"]
    assert tariff["activation_cost"] != tariff["equipment_cost"]
    terminal = fixtures["terminal_model"]
    assert terminal["mass_kg"] is not None and terminal["mass_basis"] == "antenna"
