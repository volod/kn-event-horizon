"""The curated CLI path, review queue, WARC evidence and archive-only rebuild."""

import json
import shutil
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa

import kn.domains.space
from kn import operations
from kn.archive import Archive
from kn.cli import main
from kn.contracts.document import read_document
from kn.db.connection import engine_from_env
from kn.engine import runner, snapshot
from kn.engine.state import ATTEMPTS, BATCHES, state_table
from kn.evidence.ranking import RankTable
from kn.evidence.store import evidence_tables
from kn.sources.ranks import Override
from tests.engine.conftest import DOMAIN, ProfileFile
from tests.engine.test_mapped_run import MASS, claims_by_field, configure, policy_contract
from tests.engine.test_snapshot import forbid_network, invoke, rows
from tests.sources.lifecycle_support import SOURCE, stage_profile


@pytest.fixture
def profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ProfileFile:
    monkeypatch.setattr(kn.domains.space, "__path__", [*kn.domains.space.__path__, str(DOMAIN)])
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", str(tmp_path / "archive"))
    monkeypatch.setenv("KN_RAW_INDEX_DIR", "")
    monkeypatch.setattr("kn.engine.http.network.address_for", forbid_network)
    path = stage_profile(tmp_path)
    return configure_curated(ProfileFile(path, read_document(path)), tmp_path)


def configure_curated(profile: ProfileFile, root: Path) -> ProfileFile:
    directory = "domains/space/curation"
    shutil.copytree(DOMAIN / "curation", root / directory)
    profile.config["access"] = {
        "method": "curated_file",
        "curated": {
            "directory": directory,
            "uri_field": "cited_uri",
            "capture_time_field": "captured_at",
            "curator_field": "curator",
            "cited_sources": {
                "operator-a.example": "space:row-4",
                "operator-b.example": "space:row-5",
            },
            "capture_hosts": ["operator-a.example"],
        },
    }
    configure(profile)
    profile.config["mapping"]["identifiers"] = [
        {
            "native": "object",
            "namespace": "fixture-object",
            "issuing_authority": "fixture",
            "authority_level": "authoritative",
        }
    ]
    profile.save()
    return profile


def _fact_state(engine: sa.Engine) -> dict[str, list[dict[str, Any]]]:
    names = ("claims", "evidence_records", "canonical_facts", "review_items", "selection_outcomes")
    return {
        name: rows(
            engine, evidence_tables()[name], next(iter(evidence_tables()[name].primary_key)).name
        )
        for name in names
    }


def test_citations_capture_conflict_and_rebuild(
    engine: sa.Engine,
    command_database: sa.URL,
    committed_database: str,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(runner, "deployed_contracts", policy_contract)
    monkeypatch.setattr("kn.engine.curated.runner.deployed_contracts", policy_contract)
    monkeypatch.setattr(operations, "engine_from_env", lambda role="reader": engine)
    monkeypatch.setenv("KN_DATABASE_URL", str(command_database.set(database=committed_database)))
    monkeypatch.setattr(runner, "engine_from_env", engine_from_env)
    ranks = RankTable(
        (
            Override(source_id=SOURCE, rank="owner_entered"),
            Override(source_id="space:row-4", rank="first_party", field_group=MASS),
            Override(source_id="space:row-5", rank="first_party"),
        )
    )
    monkeypatch.setattr(RankTable, "read", lambda: ranks)

    result = invoke(profile, caplog)
    assert (result["status"], result["quarantine_count"], result["requests_used"]) == (
        "partial",
        1,
        0,
    )
    assert result["quality"]["rules"] == {"citation_missing": 2}
    original = _fact_state(engine)
    _assert_claims_and_review(engine, original, caplog)
    _assert_page(Archive.configured())
    assert invoke(profile, caplog)["status"] == "not_modified"
    assert invoke(profile, caplog, "--archive-run-id", result["run_id"])["status"] == "skipped"
    _correct_citation(engine, profile, caplog, tmp_path)
    corrected = _fact_state(engine)

    shutil.rmtree(tmp_path / "domains")
    for _ in range(2):
        assert main(["--json", "db", "rebuild"]) == 0
        assert _fact_state(engine) == corrected
    assert Archive.configured().verify()["status"] == "verified"


@pytest.mark.parametrize("captured", ["1969-12-31T23:59:59Z", "0026-01-05T08:00:00Z"])
def test_a_capture_time_without_a_key_quarantines_its_row_only(
    engine: sa.Engine,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    captured: str,
) -> None:
    monkeypatch.setattr(runner, "deployed_contracts", policy_contract)
    monkeypatch.setattr("kn.engine.curated.runner.deployed_contracts", policy_contract)
    monkeypatch.setattr(operations, "engine_from_env", lambda role="reader": engine)
    filename = tmp_path / "domains/space/curation/observations.json"
    payload = json.loads(filename.read_text(encoding="ascii"))
    payload["records"][0]["captured_at"] = captured
    filename.write_text(json.dumps(payload), encoding="ascii")

    result = invoke(profile, caplog)
    assert result["status"] == "partial"
    assert result["quality"]["rules"] == {"citation_invalid": 1, "citation_missing": 2}
    before = _fact_state(engine)
    assert before["claims"]
    assert invoke(profile, caplog)["status"] == "not_modified"
    assert main(["--json", "db", "rebuild"]) == 0
    assert _fact_state(engine) == before


def _assert_claims_and_review(
    engine: sa.Engine, original: dict[str, list[dict[str, Any]]], caplog: pytest.LogCaptureFixture
) -> None:
    mass = claims_by_field(engine)[MASS]
    assert len(mass) == 2 and {row["source_id"] for row in mass} == {SOURCE}
    assert {row["value_number"] for row in mass} == {176.5, 171}
    assert {row["observed_at"] for row in mass} == {datetime(2026, 1, 5, 8, tzinfo=UTC)}
    (review,) = original["review_items"]
    (fact,) = original["canonical_facts"]
    assert review["kind"] == "fact_conflict" and fact["review_item_id"] == review["item_id"]
    assert {row["cited_source_id"] for row in original["evidence_records"]} == {
        "space:row-4",
        "space:row-5",
    }
    assert {row["curator"] for row in original["evidence_records"]} == {"fixture-analyst"}
    criteria = [json.loads(row["criteria_json"]) for row in original["selection_outcomes"]]
    assert {item["source_rank"] for item in criteria} == {"first_party"}
    assert {item["source_id"] for item in criteria} == {"space:row-4", "space:row-5"}
    assert main(["--json", "review", "list"]) == 0
    queue = json.loads(caplog.records[-1].message)
    assert review["item_id"] in {item["item_id"] for item in queue["items"]}


def _assert_page(archive: Archive) -> None:
    (page,) = [row for row in archive.iter_metadata() if row.mime_type == "text/html"]
    stored = BytesIO()
    archive.replay(page.record_id, stored)
    assert page.kind == "resource" and page.origin_uri == "https://operator-a.example/mass"
    assert stored.getvalue() == (DOMAIN / "curation/pages/operator-a.html").read_bytes()


def _correct_citation(
    engine: sa.Engine, profile: ProfileFile, caplog: pytest.LogCaptureFixture, root: Path
) -> None:
    filename = root / "domains/space/curation/observations.json"
    payload = json.loads(filename.read_text(encoding="ascii"))
    payload["records"][1]["cited_uri"] = "https://operator-b.example/corrected-reference"
    filename.write_text(json.dumps(payload), encoding="ascii")
    assert invoke(profile, caplog)["checkpoint_revision"] == 2
    mass = claims_by_field(engine)[MASS]
    (updated,) = [row for row in mass if row["origin_uri"].endswith("/corrected-reference")]
    assert updated["value_number"] == 171
    (previous,) = [row for row in mass if row["claim_key"] == updated["supersedes"]]
    assert previous["origin_uri"] == "https://operator-b.example/mass"


def test_unapproved_attachment_refuses_without_archiving(
    engine: sa.Engine,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
) -> None:
    profile.config["access"]["curated"]["capture_hosts"] = ["operator-b.example"]
    profile.save()
    result = invoke(profile, caplog, exit_code=1)
    assert (result["status"], result["error_code"]) == ("blocked", "permission_denied")
    assert rows(engine, evidence_tables()["claims"]) == []
    assert not (tmp_path / "archive" / "captures").exists()


@pytest.mark.parametrize("suffix", ["?access_token=fixture-value", "#access_token=fixture-value"])
def test_secret_in_citation_refuses_before_warc(
    engine: sa.Engine,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
    suffix: str,
) -> None:
    filename = tmp_path / "domains/space/curation/observations.json"
    payload = json.loads(filename.read_text(encoding="ascii"))
    payload["records"][0]["cited_uri"] += suffix
    filename.write_text(json.dumps(payload), encoding="ascii")
    result = invoke(profile, caplog, exit_code=1)
    assert (result["status"], result["error_code"]) == ("failed", "payload_invalid")
    assert rows(engine, evidence_tables()["evidence_records"]) == []
    assert not (tmp_path / "archive" / "captures").exists()


def test_resume_reads_committed_rows_without_the_curation_directory(
    engine: sa.Engine,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def interrupt(*args: object, **kwargs: object) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(snapshot, "finish", interrupt)
        with pytest.raises(KeyboardInterrupt):
            runner.source_operation(profile.path, tmp_path)
    (pending,) = rows(engine, state_table(ATTEMPTS))
    assert pending["status"] is None
    assert rows(engine, state_table(BATCHES)) == []
    shutil.rmtree(tmp_path / "domains")
    result = invoke(profile, caplog)
    assert (result["run_id"], result["attempt"], result["status"]) == (
        pending["run_id"],
        2,
        "partial",
    )
    assert len(claims_by_field(engine)[MASS]) == 2
