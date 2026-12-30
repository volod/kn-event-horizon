"""Rebuild replays captures of one instant in the order in which the journal recorded them."""

import json
from datetime import UTC, datetime, tzinfo
from pathlib import Path
from uuid import UUID

import pytest
import sqlalchemy as sa

from kn import operations
from kn.archive import Archive
from kn.cli import main
from kn.db import rebuild as rebuilding
from kn.engine import attempts, captures, runner
from kn.evidence.store import evidence_tables
from kn.identity.journal import Journal
from kn.identity.model import Version
from tests.engine.conftest import ProfileFile, Site
from tests.engine.test_mapped_run import MASS, RECORDS, body, configure, policy_contract
from tests.engine.test_snapshot import invoke, rows

INSTANT = datetime(2026, 1, 1, 12, tzinfo=UTC)


class Stopped(datetime):
    @classmethod
    def now(cls, tz: tzinfo | None = None) -> datetime:
        return INSTANT


# The archive lists batches of one instant by run ID, so the second pair is listed against its loads.
@pytest.mark.parametrize(("runs", "follows_archive"), [((1, 2), True), ((2, 1), False)])
def test_rebuild_restores_two_captures_of_one_instant(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    runs: tuple[int, int],
    follows_archive: bool,
) -> None:
    monkeypatch.setattr(operations, "engine_from_env", lambda role="reader": engine)
    monkeypatch.setattr(captures, "datetime", Stopped)
    identifiers = iter(UUID(int=number, version=4) for number in runs)
    monkeypatch.setattr(attempts, "uuid4", lambda: next(identifiers))
    claims = evidence_tables()["claims"]
    assert invoke(profile, caplog)["claim_count"] == 3
    payload = json.loads(site.body)
    payload["records"][0]["name"] = "Second"
    site.body = json.dumps(payload).encode("ascii")
    second = invoke(profile, caplog)
    assert (second["status"], second["claim_count"]) == ("success", 1)
    stored = rows(engine, claims, "claim_key")

    journaled = [
        item.payload.archive_record_id
        for item in Journal(tmp_path).read()
        if isinstance(item.payload, Version)
    ]
    replayed = [item.record_id for item in Archive.configured().iter_metadata()]
    assert (replayed == list(dict.fromkeys(journaled))) == follows_archive

    for _ in range(2):
        assert main(["--json", "db", "rebuild"]) == 0
        assert rows(engine, claims, "claim_key") == stored


@pytest.mark.parametrize("runs", [(1, 2), (2, 1)])
def test_the_later_of_two_values_of_one_instant_is_the_fact(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    runs: tuple[int, int],
) -> None:
    monkeypatch.setattr(operations, "engine_from_env", lambda role="reader": engine)
    monkeypatch.setattr(runner, "deployed_contracts", policy_contract)
    replay = rebuilding.replay_archive
    monkeypatch.setattr(
        rebuilding,
        "replay_archive",
        lambda connection, data_dir, _: replay(connection, data_dir, policy_contract()),
    )
    monkeypatch.setattr(captures, "datetime", Stopped)
    identifiers = iter(UUID(int=number, version=4) for number in runs)
    monkeypatch.setattr(attempts, "uuid4", lambda: next(identifiers))
    configure(profile)
    site.body = body(RECORDS)
    invoke(profile, caplog)
    changed = [{**item, "mass": 180000} if item["id"] == "sat-1" else item for item in RECORDS]
    site.body = body(changed)
    assert invoke(profile, caplog)["claim_count"] == 1

    tables = evidence_tables()
    stored = _projected(engine)
    (fact,) = (row for row in stored["canonical_facts"] if row["field_id"] == MASS)
    (claim,) = (
        row
        for row in rows(engine, tables["claims"], "claim_key")
        if row["claim_key"] == fact["claim_key"]
    )
    assert (claim["original_value"], fact["knowledge_to"]) == ("180000", None)
    for _ in range(2):
        assert main(["--json", "db", "rebuild"]) == 0
        assert _projected(engine) == stored


def _projected(engine: sa.Engine) -> dict[str, list[dict]]:
    tables = evidence_tables()
    return {
        "claims": rows(engine, tables["claims"], "claim_key"),
        "canonical_facts": rows(engine, tables["canonical_facts"], "fact_version_id"),
        "selection_outcomes": rows(engine, tables["selection_outcomes"], "outcome_id"),
    }
