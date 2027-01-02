"""The retention command and offline rebuild with real PostgreSQL projections."""

import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa

from kn import operations
from kn.archive import Archive, inputs
from kn.cli import main
from kn.engine import retention, runner, snapshot
from kn.evidence.store import evidence_tables
from tests.archive.fixtures import LIMITS, batch, capture
from tests.archive.withdrawals import withdraw as withdraw_captures
from tests.engine.conftest import ProfileFile
from tests.engine.test_curated_run import _correct_citation
from tests.engine.test_curated_run import profile as profile
from tests.engine.test_mapped_run import MASS, claims_by_field, policy_contract
from tests.engine.test_snapshot import invoke, rows
from tests.engine.withdrawal_race import withdraw_before_load
from tests.sources.lifecycle_support import SOURCE


@pytest.fixture
def retention_command(
    engine: sa.Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> list[str]:
    monkeypatch.setattr(runner, "deployed_contracts", policy_contract)
    monkeypatch.setattr("kn.engine.curated.runner.deployed_contracts", policy_contract)
    monkeypatch.setattr(retention, "deployed_contracts", policy_contract)
    monkeypatch.setattr(operations, "engine_from_env", lambda role="reader": engine)
    policy = tmp_path / "retention.json"
    policy.write_text(json.dumps({"purge_scopes": [SOURCE.replace(":", ".")]}), encoding="ascii")
    return ["--json", "raw", "enforce-retention", "--policy", str(policy)]


def _expiry(archive: Archive, run_id: str) -> str:
    timestamps: list[datetime] = []
    for item in archive.iter_metadata():
        if item.batch.run_id == run_id:
            assert item.retention.expires_at is not None
            timestamps.append(item.retention.expires_at)
    return max(timestamps).isoformat()


def _withdrawn(engine: sa.Engine) -> list[dict[str, Any]]:
    table = evidence_tables()["claim_evidence_status"]
    return [
        row for row in rows(engine, table, "claim_key") if row["status"] == "evidence_tombstoned"
    ]


def _current_mass(engine: sa.Engine) -> set[str]:
    facts = evidence_tables()["canonical_facts"]
    return {
        row["claim_key"]
        for row in rows(engine, facts)
        if row["knowledge_to"] is None and row["field_id"] == MASS
    }


def test_retention_survives_rebuild_with_a_retained_successor(
    engine: sa.Engine,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
    retention_command: list[str],
) -> None:
    first = invoke(profile, caplog)
    old = {row["claim_key"] for row in rows(engine, evidence_tables()["claims"])}
    _correct_citation(engine, profile, caplog, tmp_path)
    archive = Archive.configured()
    (new,) = [row for row in claims_by_field(engine)[MASS] if row["supersedes"]]
    kept = archive.metadata(new["fetch_id"]).batch.run_id
    selected = _current_mass(engine)
    cutoff = _expiry(archive, first["run_id"])
    assert main([*retention_command, "--at", cutoff]) == 0
    marked = _withdrawn(engine)
    assert {row["claim_key"] for row in marked} == old
    times = {stone.record_id: stone.withdrawn_at for stone in archive.tombstones()}
    assert all(row["tombstoned_at"] == times[row["archive_record_id"]] for row in marked)
    assert {item.batch.run_id for item in archive.iter_metadata()} == {kept}
    assert main([*retention_command, "--at", cutoff]) == 0
    assert json.loads(caplog.messages[-1]) == {
        "claims_updated": 0,
        "copies_loaded": 0,
        "datasets_updated": 0,
        "review_items_deleted": 0,
        "sources_unread": [],
        "status": "retention_enforced",
        "withdrawn": [],
    }
    assert _withdrawn(engine) == marked
    masses = claims_by_field(engine)[MASS]
    _assert_other_row_stays([row for row in masses if row != new], old, kept)
    assert _current_mass(engine) == selected

    shutil.rmtree(tmp_path / "domains")
    assert main(["--json", "db", "rebuild"]) == 0
    assert _withdrawn(engine) == marked
    assert claims_by_field(engine)[MASS] == masses
    assert _current_mass(engine) == selected
    assert archive.verify()["status"] == "verified"


def _assert_other_row_stays(rows: list[dict[str, Any]], old: set[str], kept: str) -> None:
    """The kept batch states the mass of the other row too, so the two values still conflict."""
    (renewed,) = rows
    assert renewed["renews"] in old
    assert Archive.configured().metadata(renewed["fetch_id"]).batch.run_id == kept


@pytest.mark.parametrize("source_id", ["space:other", SOURCE], ids=["other-source", "same-source"])
def test_a_refused_capture_keeps_no_withdrawn_claim_current(
    engine: sa.Engine,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    retention_command: list[str],
    source_id: str,
) -> None:
    """A later redaction can refuse what an earlier one stored, and then it is no kept copy."""
    first = invoke(profile, caplog)
    archive = Archive.configured()
    keys = {row["claim_key"] for row in rows(engine, evidence_tables()["claims"])}
    command = [*retention_command, "--at", _expiry(archive, first["run_id"])]
    refused = capture(origin_uri="https://example.test/catalog?session=abcdef")
    archive.commit(batch(source=source_id.partition(":")[2]), [refused], limits=LIMITS)
    monkeypatch.setattr(inputs, "_SECRET_QUERY", inputs._SECRET_QUERY | {"session"})
    assert main(command) == 0
    assert {row["claim_key"] for row in _withdrawn(engine)} == keys
    unread = [SOURCE] if source_id == SOURCE else []
    assert json.loads(caplog.messages[-1])["sources_unread"] == unread


def test_rebuild_recovers_claim_status_after_aborted_database_projection(
    engine: sa.Engine,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    retention_command: list[str],
) -> None:
    first = invoke(profile, caplog)
    archive = Archive.configured()
    keys = {row["claim_key"] for row in rows(engine, evidence_tables()["claims"])}
    command = [*retention_command, "--at", _expiry(archive, first["run_id"])]

    def interrupt(*args: object) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(retention, "withdraw", interrupt)
        with pytest.raises(KeyboardInterrupt):
            main(command)

    assert _withdrawn(engine) == []
    assert tuple(archive.iter_metadata()) == ()
    assert main(["--json", "db", "rebuild"]) == 0
    assert {row["claim_key"] for row in _withdrawn(engine)} == keys
    assert rows(engine, evidence_tables()["claims"]) == []


def test_a_page_copy_withdrawn_before_the_load_refuses_the_whole_batch(
    engine: sa.Engine,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    retention_command: list[str],
) -> None:
    """The load reads only the observation files, but a claim can cite the copy of its page."""

    def withdraw(archive: Archive) -> object:
        (copy,) = [item for item in archive.iter_metadata() if item.mime_type == "text/html"]
        return withdraw_captures(archive, copy.record_id)

    withdraw_before_load(monkeypatch, snapshot, withdraw)
    refused = invoke(profile, caplog, exit_code=1)
    assert (refused["status"], refused["error_code"]) == ("failed", "integrity_lost")
    assert rows(engine, evidence_tables()["claims"]) == []
