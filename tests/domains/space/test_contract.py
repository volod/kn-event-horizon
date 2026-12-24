"""The canonical space contract binds the reviewed table specs and stays apart from SATCOM."""

import json
from pathlib import Path

from kn.contracts.physical import extensions
from kn.contracts.registry import registered_contracts
from kn.domains.space.contract import (
    CONTRACT,
    REFERENCES,
    binding_problems,
    satcom_boundary_problems,
    space_contract,
)
from kn.domains.space.odcs import (
    PACKAGED,
    REVIEWED,
    contract_document,
    encoded,
    references_document,
)
from kn.domains.space.profiles import profile_document, profile_name
from kn.domains.space.schema import CONTRACT_ID, TABLES, table_names
from kn.quality.project_root import discover_project_root

ROOT = discover_project_root()


def test_the_registered_contract_binds_every_reviewed_table() -> None:
    assert CONTRACT_ID in {item.contract_id for item in registered_contracts()}
    contract = space_contract()
    assert contract.schema == "space"
    assert binding_problems(contract) == []
    assert satcom_boundary_problems() == []
    assert tuple(table.name for table in contract.tables) == table_names()
    assert len(TABLES) == 29


def test_reviewed_and_packaged_contract_bytes_stay_identical() -> None:
    reviewed = ROOT / REVIEWED
    assert (reviewed / "space.odcs.json").read_bytes() == CONTRACT.read_bytes()
    assert (reviewed / "references.json").read_bytes() == REFERENCES.read_bytes()
    assert CONTRACT == PACKAGED / "1.0.0.json"


def test_the_committed_contract_and_profiles_regenerate_from_the_reviewed_specs() -> None:
    """Enums, presence rules, indexes and policies cannot drift from the table specs."""
    assert CONTRACT.read_bytes() == encoded(contract_document())
    assert REFERENCES.read_bytes() == encoded(references_document())
    profiles = ROOT / REVIEWED / "match-profiles"
    expected = {profile_name(table) for table in TABLES if table.match_profile}
    assert {path.name for path in profiles.glob("*.json")} == expected
    for table in TABLES:
        if table.match_profile:
            stored = (profiles / profile_name(table)).read_bytes()
            assert stored == encoded(profile_document(table.name)), table.name


def test_planned_actual_catalog_and_tariff_amounts_use_separate_fields() -> None:
    tables = {table.name: {field.name for field in table.fields} for table in TABLES}
    assert {"scheduled_time", "actual_time"} <= tables["launch_event"]
    assert "launch_time" not in tables["launch_event"]
    assert {"catalog_status", "operational_status"} <= tables["spacecraft"]
    assert "status" not in tables["spacecraft"]
    tariff = tables["tariff_observation"]
    assert {"recurring_amount", "activation_cost", "equipment_cost"} <= tariff
    assert "amount" not in tariff
    model = tables["spacecraft_model"]
    craft = tables["spacecraft"]
    assert {"dry_mass_kg", "launch_mass_kg"} <= model
    assert "norad_id" not in model and "cospar_id" not in model
    assert {"norad_id", "cospar_id"} <= craft


def test_design_minimum_fields_and_set_projection_provenance() -> None:
    tables = {table.name: {field.name for field in table.fields} for table in TABLES}
    assert "dimensions" in tables["spacecraft_model"]
    assert "dimensions" in tables["terminal_model"]
    assert "service_tags" in tables["constellation"]
    assert "enabling_constellations" in tables["service"]
    for name in ("organization_alias", "organization_role", "spacecraft_identifier"):
        assert {"projected_at", "fact_digest"} <= tables[name]


def test_canonical_observations_do_not_claim_satcom_lineage() -> None:
    contract = space_contract()
    for table in contract.tables:
        lineage = extensions(table).get("lineageRefs") or []
        datasets = {item["dataset"] for item in lineage}
        assert "kn.space.satcom" not in datasets, table.name
    visibility = next(table for table in contract.tables if table.name == "visibility_statistic")
    assert extensions(visibility)["lineageRefs"] == [
        {"dataset": "kn.space.model", "mapping": "space.visibility-geometry-v1"}
    ]
    assignment = next(table for table in contract.tables if table.name == "system_band_assignment")
    assert extensions(assignment)["lineageRefs"] == [
        {"dataset": "kn.space.model", "mapping": "space.ieee-band-v1"}
    ]


def test_visibility_and_weather_stay_apart_from_coverage() -> None:
    tables = {table.name: {field.name for field in table.fields} for table in TABLES}
    for name in ("visibility_statistic", "space_weather_observation", "space_weather_alert"):
        assert "coverage_kind" not in tables[name]
        assert "availability_status" not in tables[name]
    weather = tables["space_weather_observation"]
    assert {"kind", "issue_time", "value_or_level"} <= weather
    alert = tables["space_weather_alert"]
    assert {"message_type", "message_id"} <= alert
    visibility = tables["visibility_statistic"]
    assert {"elevation_mask_deg", "share_min", "method_version"} <= visibility


def test_identity_attributes_match_the_reviewed_profiles() -> None:
    contract = space_contract()
    profiles = ROOT / REVIEWED / "match-profiles"
    for table in contract.tables:
        identity = extensions(table).get("identity")
        if identity is None:
            continue
        profile_name = identity["matchProfile"].split(".", 1)[1] + ".json"
        profile = json.loads((profiles / profile_name).read_text(encoding="ascii"))
        declared = {
            (item["fieldId"], item["normalizer"], item["comparator"], item["authority"])
            for item in identity["attributes"]
        }
        reviewed = {
            (item["field_id"], item["normalizer"], item["comparator"], item["authority"])
            for item in profile["attributes"]
        }
        assert declared == reviewed, table.name
        assert profile["calibrated"] is False
        assert Path(profile_name).name == profile_name
