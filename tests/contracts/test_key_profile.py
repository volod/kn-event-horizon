"""One declared key gives the same native form in SQL, JSON Schema, Avro, Pydantic and search."""

import json
import re
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from kn.contracts import load_contract
from kn.contracts.exports import artifacts
from kn.contracts.key_bindings import binding_problems
from kn.contracts.registry import registered_contracts
from kn.contracts.schemas import RESOURCES
from kn.keys.kinds import RECIPES
from kn.keys.registry import key_space
from tests.contracts.key_fixture import column, content, document, evidence, load

VECTORS = json.loads((RESOURCES / "keys/kn-vectors.json").read_text(encoding="ascii"))
EVIDENCE = VECTORS["evidence"]["positive"][0]["key"]
CLAIM = VECTORS["claim"]["positive"][0]["key"]
STAGED = VECTORS["stagedfetch"]["positive"][0]["key"]
ARCHIVE = "urn:uuid:3f0c8a52-9d41-5c1e-8b7a-2f6d4e5c9a10"
DIGEST = "ab" * 32


@pytest.fixture
def compiled(tmp_path: Path) -> dict[str, str]:
    return artifacts(load(tmp_path, document()))


def test_postgresql_stores_uuid_and_bytes_with_definite_checks(compiled: dict[str, str]) -> None:
    ddl = compiled["postgresql/schema.sql"]
    assert re.search(r"evidence_id UUID NOT NULL", ddl)
    assert re.search(r"code_digest BYTEA NOT NULL", ddl)
    checks = [line for line in ddl.splitlines() if "CHECK" in line]
    assert len(checks) == 8
    assert all("IS true" in line for line in checks)
    # The version extraction of PostgreSQL is null for another variant, so no check may use it.
    assert "uuid_extract_version" not in ddl
    optional = next(line for line in checks if "supersedes" in line)
    assert "supersedes IS NULL OR" in optional
    required = next(line for line in checks if "code_digest" in line)
    assert "IS NULL" not in required


def test_json_schema_has_one_alternative_for_each_form(compiled: dict[str, str]) -> None:
    fields = json.loads(compiled["jsonschema/evidence_records.json"])["properties"]
    assert re.fullmatch(fields["evidence_id"]["pattern"], EVIDENCE)
    assert not re.search(fields["evidence_id"]["pattern"], CLAIM)
    forms = [item["pattern"] for item in fields["fetch_id"]["anyOf"]]
    assert [bool(re.fullmatch(forms[0], text)) for text in (ARCHIVE, STAGED)] == [True, False]
    assert [bool(re.fullmatch(forms[1], text)) for text in (ARCHIVE, STAGED)] == [False, True]
    assert '"format": "uuid"' not in compiled["jsonschema/evidence_records.json"]


def test_avro_names_a_fixed_type_once_and_then_refers_to_it(compiled: dict[str, str]) -> None:
    fields = {
        item["name"]: item["type"] for item in json.loads(compiled["avro/claims.json"])["fields"]
    }
    assert fields["claim_key"] == {
        "type": "fixed",
        "name": "claim",
        "namespace": "kn.key",
        "size": 16,
    }
    assert fields["supersedes"] == ["null", "kn.key.claim"]
    assert fields["previous"][1]["size"] == 32
    record = {
        item["name"]: item["type"]
        for item in json.loads(compiled["avro/evidence_records.json"])["fields"]
    }
    assert [item["name"] for item in record["fetch_id"]] == ["archive_id", "stagedfetch"]


def test_search_keeps_a_key_whole(compiled: dict[str, str]) -> None:
    mapping = json.loads(compiled["elasticsearch/claims.json"])["properties"]
    assert {mapping[name]["type"] for name in ("claim_key", "supersedes", "kn_id")} == {"keyword"}


def test_the_generated_model_accepts_only_the_declared_kinds(compiled: dict[str, str]) -> None:
    space: dict[str, Any] = {"__name__": "generated_keys"}
    exec(compile(compiled["pydantic/models.py"], "models.py", "exec"), space)
    model = next(
        value
        for value in space.values()
        if isinstance(value, type) and "fetch_id" in getattr(value, "model_fields", {})
    )
    row = {"evidence_id": EVIDENCE, "fetch_id": ARCHIVE, "code_digest": DIGEST}
    for fetch in (ARCHIVE, STAGED):
        model(**{**row, "fetch_id": fetch})
    for change in (
        {"evidence_id": CLAIM},
        {"fetch_id": ARCHIVE.upper()},
        {"fetch_id": EVIDENCE},
        {"code_digest": DIGEST.upper()},
        {"code_digest": DIGEST + "\n"},
    ):
        with pytest.raises(ValidationError):
            model(**{**row, **change})


def test_a_derived_key_outside_the_primary_key_arbitrates_a_conflict(tmp_path: Path) -> None:
    keys = [
        column("row_no", logical="integer", primary=True),
        column("relation_key", content("relation"), physical="uuid", required=True),
        column("assertion_id", content("assertion", repeats=True), physical="uuid", required=True),
    ]
    compiled = artifacts(load(tmp_path, document(relation_assertions=keys)))
    ddl = compiled["postgresql/schema.sql"]
    unique = [line for line in ddl.splitlines() if "UNIQUE" in line]
    assert len(unique) == 1
    assert "(relation_key)" in unique[0]
    assert "DEFERRABLE" not in unique[0]
    table = json.loads(compiled["postgresql/metadata.json"])["tables"]["relation_assertions"]
    assert [(item["columns"], item["deferrable"]) for item in table["unique_keys"]] == [
        (["relation_key"], False)
    ]


def test_a_column_without_a_physical_type_keeps_its_text_form(tmp_path: Path) -> None:
    fields = evidence()
    for field in fields:
        field.pop("physicalType")
    compiled = artifacts(load(tmp_path, document(evidence_records=fields)))
    assert "UUID" not in compiled["postgresql/schema.sql"]
    assert "CHECK" not in compiled["postgresql/schema.sql"]
    schema = json.loads(compiled["jsonschema/evidence_records.json"])["properties"]
    assert schema["evidence_id"]["type"] == "string"
    assert "pattern" not in schema["evidence_id"]


def test_a_new_descriptive_column_leaves_every_key_unchanged(tmp_path: Path) -> None:
    """The recipe, and not the column list, decides what a key covers."""
    path = RESOURCES / "evidence/claims/1.0.0.json"
    data = json.loads(path.read_text(encoding="ascii"))
    before = {item.label: item for item in RECIPES}
    table = next(item for item in data["schema"] if item["name"] == "claims")
    planted = column("curation_note", description="Free note of the curator")
    planted["customProperties"] = [
        {"property": "kn.fieldId", "value": "evidence.claims.curation_note"}
    ]
    table["properties"].insert(0, planted)
    coverage = next(
        item for item in table["customProperties"] if item["property"] == "kn.humanVerification"
    )
    coverage["value"]["recordFields"].append("evidence.claims.curation_note")
    changed = tmp_path / "claims.json"
    changed.write_text(json.dumps(data), encoding="ascii")
    contract = load_contract(changed)
    assert contract.tables != load_contract(path).tables
    contracts = [
        contract if item.contract_id == contract.contract_id else item
        for item in registered_contracts()
    ]
    assert list(binding_problems(contracts)) == []
    assert {item.label: item for item in RECIPES} == before
    for label, cases in VECTORS.items():
        for case in cases["positive"]:
            assert key_space().derive(label, json.loads(case["raw"])).text == case["key"]
