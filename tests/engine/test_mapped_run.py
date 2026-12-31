"""Mapping and quality rules through the normal run and replay commands."""

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa

from kn.contracts.model import Contract, Field, Table, canonical
from kn.engine import runner
from kn.engine.state import BATCHES, CHECKPOINTS, ERRORS, state_table
from kn.evidence.store import evidence_tables
from kn.review.model import digest
from tests.engine.conftest import ProfileFile, Site, build_database
from tests.engine.test_snapshot import forbid_network, invoke, rows
from tests.evidence.selection_fixtures import POLICY

FINGERPRINT = digest({"fixture": "mapped", "version": 1})
MASS = "fixture.record.mass"
STOPS = ["schema_drift", "integrity_lost"]
RECORDS: list[dict[str, Any]] = [
    {"_class": "operator", "id": "op-1", "name": "Operator", "code": "OP1"},
    {
        "_class": "satellite",
        "id": "sat-1",
        "name": "Sich-2",
        "mass": 176500,
        "status": "001",
        "documents": ["a.pdf", "b.pdf"],
        "operator": "op-1",
        "code": "S1",
    },
    {"_class": "satellite", "id": "sat-2", "name": "Lost", "mass": "unknown", "code": "S2"},
    {"_class": "satellite", "id": "sat-3", "name": "Coded", "status": "Z9", "code": "S3"},
]


def configure(profile: ProfileFile, **quality: Any) -> None:
    config = profile.config
    config["parse"].update(
        entry_point="kn.domains.space.mapped_fixture:parse", schema_fingerprint=FINGERPRINT
    )
    config["mapping"] = {
        "record_key": ["id"],
        "fields": [
            {"native": "name", "field_id": "fixture.record.name"},
            {"native": "mass", "field_id": MASS, "unit": "g"},
            {"native": "status", "field_id": "fixture.record.status"},
            {"native": "code", "field_id": "fixture.record.code"},
            {
                "native": "documents",
                "field_id": "fixture.record.documents",
                "cardinality": "many",
            },
        ],
        "codes": [
            {
                "native": "status",
                "code": "001",
                "concept": "fixture.status.active",
                "mapping_type": "exactMatch",
            }
        ],
        "classes": [
            {"native": "satellite", "class_id": "fixture.record"},
            {"native": "operator", "class_id": "fixture.operator"},
        ],
        "relations": [{"native": "operator", "relation_id": "fixture.record.operated_by"}],
        "identity_attributes": [
            {
                "native": "code",
                "field_id": "fixture.record.code",
                "normalizer": "casefold-v1",
                "comparator": "exact",
                "authority_level": "source_qualified",
            }
        ],
    }
    config["quality"] = {
        "required_fields": ["id", "name"],
        "ranges": [{"field": "mass", "min": 0, "max": 10000000}],
        "expected_volume": {"min": 1, "max": 50},
        "quarantine_limit": 1,
        "batch_stop": STOPS,
        **quality,
    }
    profile.save()


def body(records: list[dict[str, Any]], **members: Any) -> bytes:
    return json.dumps({"records": records, **members}).encode()


def claims_by_field(engine: sa.Engine) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    for row in rows(engine, evidence_tables()["claims"], "claim_key"):
        grouped.setdefault(row["field_id"], []).append(row)
    return grouped


def policy_contract() -> tuple[Contract, ...]:
    mass = Field(
        name="mass",
        field_id=MASS,
        logical_type="number",
        required=False,
        primary_key=False,
        extensions_json=canonical({"updatePolicy": POLICY}),
    )
    table = Table(name="record", csv=False, fields=(mass,))
    contract = Contract(
        contract_id="fixture.mapped",
        version="1.0.0",
        digest="a" * 64,
        schema="fixture",
        source_profile="fixture",
        tables=(table,),
    )
    return (contract,)


def assert_mapped_claims(engine: sa.Engine, claims: dict[str, list[dict]]) -> None:
    (mass,) = claims[MASS]
    assert (mass["value_number"], mass["normalized_unit"], mass["conversion_rule"]) == (
        Decimal("176.5"),
        "kg",
        "g-to-kg",
    )
    assert (mass["original_value"], mass["original_unit"]) == ("176500", "g")
    assert all(row["value_number"] != 0 for row in claims[MASS])
    status = {row["original_value"]: row for row in claims["fixture.record.status"]}
    assert status["001"]["value_concept"] == "fixture.status.active"
    assert (status["Z9"]["value_text"], status["Z9"]["value_concept"]) == ("Z9", None)
    assert len(claims["fixture.record.documents"]) == 2
    (relation,) = claims["fixture.record.operated_by"]
    operator = next(row for row in claims["fixture.record.name"] if row["value_text"] == "Operator")
    assert relation["value_kn_id"] == operator["kn_id"] != relation["kn_id"]
    assert {row["value_text"] for row in claims["fixture.record.name"]} == {
        "Operator",
        "Sich-2",
        "Coded",
    }
    (fact,) = rows(engine, evidence_tables()["canonical_facts"], "fact_version_id")
    assert (fact["field_id"], fact["claim_key"]) == (MASS, mass["claim_key"])


def test_bad_rows_quarantine_and_mapped_claims_load(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(runner, "deployed_contracts", policy_contract)
    configure(profile)
    site.body = body(RECORDS)
    result = invoke(profile, caplog)
    assert (result["status"], result["record_count"], result["quarantine_count"]) == (
        "partial",
        3,
        1,
    )
    assert result["checkpoint_revision"] == 1 and result["error_code"] is None
    quality = result["quality"]
    assert quality["rules"] == {"value_invalid": 1}
    assert quality["conversions"] == {"g-to-kg": 1}
    assert quality["concept_mappings"] == {"exactMatch": 1}
    report = tmp_path / "ingestion" / result["run_id"] / "quality-1.json"
    stored = json.loads(report.read_text(encoding="ascii"))
    assert stored["quarantined_records"][0]["locator"] == "/records/2"
    assert "unknown" not in report.read_text(encoding="ascii")

    claims = claims_by_field(engine)
    assert_mapped_claims(engine, claims)

    again = invoke(profile, caplog)
    assert (again["status"], again["claim_count"]) == ("not_modified", 0)
    monkeypatch.setattr("kn.engine.http.network.address_for", forbid_network)
    build_database(engine, tmp_path)
    assert claims_by_field(engine) == claims
    replayed = invoke(profile, caplog, "--archive-run-id", result["run_id"])
    assert replayed["status"] == "skipped"
    assert claims_by_field(engine) == claims


@pytest.mark.parametrize(
    ("records", "stops", "condition"),
    [
        (
            [*RECORDS[:2], {"_class": "satellite", "name": "No key"}],
            ["record_key_missing"],
            "record_key_missing",
        ),
        ([*RECORDS, {"id": "x", "code": "X"}], ["quarantine_limit"], "quarantine_limit"),
        (RECORDS * 2, [], "integrity_lost"),
        pytest.param(
            [*RECORDS[:2], {**RECORDS[1], "mass": "unknown"}],
            [],
            "integrity_lost",
            id="duplicate-quarantined",
        ),
        (RECORDS[:1], ["volume_out_of_range"], "volume_out_of_range"),
    ],
)
def test_listed_conditions_stop_the_batch_without_moving_the_cursor(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    records: list[dict[str, Any]],
    stops: list[str],
    condition: str,
) -> None:
    configure(profile, batch_stop=[*STOPS, *stops], expected_volume={"min": 2, "max": 50})
    site.body = body(records)
    result = invoke(profile, caplog, exit_code=1)
    assert (result["status"], result["error_code"], result["checkpoint_revision"]) == (
        "failed",
        "integrity_lost",
        0,
    )
    assert result["quality"]["batch_stop"] == condition
    assert rows(engine, state_table(CHECKPOINTS)) == []
    assert rows(engine, state_table(BATCHES)) == []
    assert rows(engine, evidence_tables()["claims"]) == []
    assert rows(engine, state_table(ERRORS))[0]["error_code"] == "integrity_lost"


def test_an_unlisted_missing_key_quarantines_the_record(
    engine: sa.Engine, site: Site, profile: ProfileFile, caplog: pytest.LogCaptureFixture
) -> None:
    configure(profile, quarantine_limit=5)
    site.body = body([*RECORDS[:2], {"_class": "satellite", "name": "No key"}])
    result = invoke(profile, caplog)
    assert (result["status"], result["quarantine_count"]) == ("partial", 1)
    assert result["quality"]["rules"] == {"record_key_missing": 1, "required_missing": 1}
