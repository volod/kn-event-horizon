"""Authored proposal sets import beside converted workbooks and only add space vocabulary."""

import hashlib
import json
import re
import shutil
from pathlib import Path
from typing import Any

import pytest

from kn.contracts.diagnostics import ContractError
from kn.semantic.crosswalk import CROSSWALK_FILE, crosswalk_evidence, crosswalk_snapshot
from kn.semantic.oecd_reference import publication_references
from kn.semantic.proposals import read_proposals
from kn.semantic.seed_model import encoded
from kn.semantic.seeds import RESOURCES, reconcile, reviewed_snapshot
from kn.semantic.skos import KN, skos_graph
from tests.semantic.test_seeds import ROOT

MISSION_SET = "mission_engineering_v1"
TECHNOLOGY_SET = "current_space_technology_v1"
SETS = (MISSION_SET, TECHNOLOGY_SET)
SCHEMES = {
    "mission_architecture",
    "spacecraft_subsystems",
    "orbit_types",
    "mission_lifecycle",
    "payload_types",
    "space_environment",
    "engineering_measures",
    "organization_roles",
    "launch_vehicle_design",
    "production_methods",
    "technology_tags",
    "mission_models",
    "milestone_kinds",
    "knowledge_roles",
}


@pytest.fixture
def authored_root(tmp_path: Path) -> Path:
    for domain in ("space", "gdelt", "microelectronics"):
        source = ROOT / "domains" / domain / "seeds/proposals"
        shutil.copytree(source, tmp_path / "domains" / domain / "seeds/proposals")
    return tmp_path


@pytest.mark.parametrize(
    "damage", ["digest", "missing_sheet", "workbook", "record", "proposal_set", "converted_sheet"]
)
def test_damaged_authored_manifest_is_refused(authored_root: Path, damage: str) -> None:
    directory = authored_root / "domains/space/seeds/proposals" / MISSION_SET
    manifest = directory / "workbook.json"
    document = json.loads(manifest.read_bytes())
    sheet = document["sheets"][1]
    path = directory / sheet["file"]
    if damage == "digest":
        path.write_bytes(path.read_bytes() + b"\n")
    elif damage == "missing_sheet":
        path.unlink()
    elif damage == "workbook":
        document["workbook"] = {"file_name": "claimed.xlsx", "sha256": "0" * 64}
    elif damage == "record":
        document["authoring"]["record"] = ""
    elif damage == "proposal_set":
        document["proposal_set"] = "another_set"
    else:
        data = json.loads(path.read_bytes())
        data["source"] = {**data["source"], "authoring": "converted"}
        path.write_bytes(encoded(data))
        sheet["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest.write_bytes(encoded(document))
    with pytest.raises(ValueError):
        read_proposals(authored_root)


@pytest.mark.parametrize("name", SETS)
def test_authored_rows_have_provenance_without_a_workbook(name: str) -> None:
    rows = [row for row in read_proposals(ROOT) if row.workbook == name]
    assert rows
    for row in rows:
        assert row.provenance["proposal_set"] == name
        assert (ROOT / row.provenance["record"]).is_file()
        assert not {"workbook_file", "workbook_sha256"} & row.provenance.keys()


def _without_authored(monkeypatch: pytest.MonkeyPatch, *names: str) -> dict[str, Any]:
    from kn.semantic import seeds

    kept = [row for row in read_proposals(ROOT) if row.workbook not in names]
    monkeypatch.setattr(seeds, "read_proposals", lambda _: kept)
    review = seeds.review_schemes
    monkeypatch.setattr(
        seeds,
        "review_schemes",
        lambda snapshot, path, domain: [] if domain == "space" else review(snapshot, path, domain),
    )
    return reconcile(ROOT).documents["space"]


@pytest.mark.parametrize("names", [SETS, (TECHNOLOGY_SET,)])
def test_authored_set_only_adds_to_the_earlier_vocabulary(
    monkeypatch: pytest.MonkeyPatch, names: tuple[str, ...]
) -> None:
    after = json.loads((RESOURCES / "space.json").read_bytes())
    before = _without_authored(monkeypatch, *names)
    for name, rows in before["snapshot"].items():
        if name == "concept_schemes":  # Review metadata is projected separately.
            assert {row["id"] for row in rows} <= {row["id"] for row in after["snapshot"][name]}
            continue
        assert all(row in after["snapshot"][name] for row in rows), name
    assert all(after["provenance"][key] == value for key, value in before["provenance"].items())


def test_authored_schemes_classes_and_relations_are_loaded() -> None:
    snapshot = reviewed_snapshot()
    schemes = {row["id"]: row for row in snapshot["concept_schemes"]}
    for code in SCHEMES:
        scheme = schemes[f"space.{code}.scheme"]
        assert (scheme["origin"], scheme["verification_state"]) == ("kb_extension", "unverified")
        assert "source_uri" not in scheme
    classes = {row["id"] for row in snapshot["entity_classes"]}
    assert classes >= {
        "space.kb_extension.SpaceObject",
        "space.kb_extension.MissionOrbit",
        "space.kb_extension.OnOrbitEvent",
        "space.kb_extension.DesignVersion",
        "space.kb_extension.VehicleUnit",
        "space.kb_extension.TestEvent",
        "space.kb_extension.TechnologyMilestone",
        "space.kb_extension.ProductionObservation",
    }
    labels = {row["term_id"]: row for row in snapshot["labels"]}
    relation = "space.relations.uses_launch_vehicle.Launch_Event.Launch_Vehicle"
    assert labels[relation]["inverse_label"].startswith("vehicle_of")
    terms = {row["id"]: row for row in snapshot["terms"]}
    concepts = [row for row in snapshot["concepts"] if row["id"].split(".")[1] in SCHEMES]
    assert all(terms[row["id"]]["definition"] for row in concepts)


def test_reference_organizations_wait_for_identity_review() -> None:
    report = reconcile(ROOT).report
    rows = [row for row in report if row["provenance"]["sheet"] == "11_Reference_Organizations"]
    assert rows
    assert {row["status"] for row in rows} == {"needs_mapping"}
    assert all("identity" in row["reason"] and not row["term_ids"] for row in rows)
    roles = {row["id"] for row in reviewed_snapshot()["concepts"]}
    for row in rows:
        assert all(
            f"space.organization_roles.{code.strip()}" in roles
            for code in row["values"]["roles"].split(";")
        )


def test_crosswalk_links_loaded_concepts_with_packaged_evidence() -> None:
    rows = crosswalk_snapshot(RESOURCES)["concept_mappings"]
    concepts = {row["id"] for row in reviewed_snapshot()["concepts"]}
    evidence = crosswalk_evidence(RESOURCES)
    assert {row["source_id"].split(".")[1] for row in rows} <= SCHEMES
    assert {row["target_id"].split(".")[0] for row in rows} == {
        "space",
        "microelectronics",
        "gdelt",
    }
    for row in rows:
        assert row["mapping_type"] == "analyst_crosswalk" and row["evidence_id"] == evidence
        assert {row["source_id"], row["target_id"]} <= concepts


@pytest.mark.parametrize(
    "scheme_id", ["space.spacecraft_subsystems.scheme", "microelectronics.technology.scheme"]
)
def test_skos_export_states_the_crosswalk_from_both_sides(scheme_id: str) -> None:
    snapshot = reviewed_snapshot()
    graph = skos_graph(snapshot, scheme_id, references=publication_references(RESOURCES))
    namespace = scheme_id.removesuffix("scheme")
    rows = [
        row
        for row in crosswalk_snapshot(RESOURCES)["concept_mappings"]
        if row["source_id"].startswith(namespace) or row["target_id"].startswith(namespace)
    ]
    assert rows and len(set(graph.subject_objects(KN.analystCrosswalk))) == len(rows)


def test_pending_crosswalk_names_authored_rows_of_domains_that_are_not_loaded() -> None:
    pending = json.loads((RESOURCES / CROSSWALK_FILE).read_bytes())["pending"]
    snapshot = reviewed_snapshot()
    concepts = {row["id"] for row in snapshot["concepts"]}
    loaded = {row["domain"] for row in snapshot["namespaces"]}
    assert {row["target_domain"] for row in pending} == {"roboai", "distedge"}
    for row in pending:
        # When a domain loads, its rows move to `mappings`.
        assert row["target_domain"] not in loaded
        assert row["source_id"] in concepts
        sheet = ROOT / "domains" / row["target_domain"] / "seeds/proposals" / row["target_sheet"]
        codes = {
            value
            for record in json.loads(sheet.read_bytes())["records"]
            for value in record["values"].values()
        }
        assert row["target_code"] in codes


@pytest.mark.parametrize("damage", ["target", "duplicate", "extra", "type"])
def test_invalid_crosswalk_is_refused(tmp_path: Path, damage: str) -> None:
    resources = tmp_path / "resources"
    shutil.copytree(RESOURCES, resources)
    path = resources / CROSSWALK_FILE
    data = json.loads(path.read_bytes())
    if damage == "target":
        data["mappings"][0]["target_id"] = "gdelt.technology.MISSING"
    elif damage == "duplicate":
        data["mappings"].append(data["mappings"][0])
    elif damage == "extra":
        data["mappings"][0]["verified"] = True
    else:
        data["mapping_type"] = "exactMatch"
    path.write_bytes(encoded(data))
    with pytest.raises((ValueError, ContractError)):
        reviewed_snapshot(resources)


def test_current_technology_definitions_state_no_dated_fact() -> None:
    # A date, a serial number or a flight count belongs to a record with a source.
    rows = [row for row in read_proposals(ROOT) if row.workbook == TECHNOLOGY_SET]
    texts = [row.values["definition"] for row in rows if row.values.get("definition")]
    assert texts and not any(re.search(r"\d", text) for text in texts)
