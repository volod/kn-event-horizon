"""Pages of one record that arrive in any order, are withdrawn and are replayed by a rebuild."""

import json
from collections.abc import Callable
from datetime import UTC, datetime
from itertools import permutations
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa

from kn import operations
from kn.archive import Archive
from kn.cli import main
from kn.db import rebuild
from kn.engine import retention, runner
from kn.evidence.store import evidence_tables
from kn.identity.journal import Journal
from tests.engine.conftest import ProfileFile, Site
from tests.engine.test_mapped_run import MASS, RECORDS, body, configure, policy_contract
from tests.engine.test_retention import _expiry
from tests.engine.test_snapshot import rows
from tests.engine.test_source_replay import run_at
from tests.sources.lifecycle_support import SOURCE

JANUARY, FEBRUARY, MARCH = (datetime(2026, month, 1, tzinfo=UTC) for month in (1, 2, 3))
# The page of March empties the mass.
MASSES = {JANUARY: 1000, FEBRUARY: 2000, MARCH: None}
STORED = {
    "claims": "claim_key",
    "claim_confirmations": "confirmation_id",
    "claim_evidence_status": "claim_key",
    "withdrawn_claims": "claim_key",
    "canonical_facts": "fact_version_id",
    "review_items": "item_id",
}
# The page of March repeats the mass of January.
REPEATED = {JANUARY: 1000, FEBRUARY: 2000, MARCH: 1000}
# Fetch the page of an instant, with a clock that stands there. A stated mass replaces that of MASSES.
type Load = Callable[..., str]


@pytest.fixture
def load(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> Load:
    """Loads, sweeps and rebuilds select the mass by one policy."""
    replay = rebuild.replay_archive
    monkeypatch.setattr(operations, "engine_from_env", lambda role="reader": engine)
    monkeypatch.setattr(runner, "deployed_contracts", policy_contract)
    monkeypatch.setattr(retention, "deployed_contracts", policy_contract)
    monkeypatch.setattr(
        rebuild,
        "replay_archive",
        lambda connection, data_dir, _: replay(connection, data_dir, policy_contract()),
    )
    configure(profile)

    def run(instant: datetime, mass: int | None = None) -> str:
        records = [{**RECORDS[1], "operator": None, "mass": mass or MASSES[instant]}]
        if mass is not None:
            # Another record changes, so a page that repeats the mass is not left out as unchanged.
            records.append({**RECORDS[0], "name": f"Operator {instant.month}"})
        site.body = body(records)
        return run_at(monkeypatch, instant, profile, caplog)

    return run


def _stored(engine: sa.Engine) -> dict[str, list[dict[str, Any]]]:
    return {name: rows(engine, evidence_tables()[name], key) for name, key in STORED.items()}


def _masses(engine: sa.Engine) -> dict[str, dict[str, Any]]:
    claims = _stored(engine)["claims"]
    return {row["claim_key"]: row for row in claims if row["field_id"] == MASS}


def _current(engine: sa.Engine) -> list[str | None]:
    """The claims of the current facts about the mass."""
    facts = _stored(engine)["canonical_facts"]
    return [
        row["claim_key"] for row in facts if row["field_id"] == MASS and row["knowledge_to"] is None
    ]


@pytest.mark.parametrize("order", tuple(permutations(MASSES)))
def test_every_order_of_the_pages_is_restored_with_one_value(
    engine: sa.Engine, load: Load, tmp_path: Path, order: tuple[datetime, ...]
) -> None:
    """The clock is set back between the loads, so a rebuild replays the empty page last."""
    for instant in order:
        load(instant)
    stored, masses = _stored(engine), _masses(engine)
    replaced = {row["supersedes"] for row in masses.values()}
    replaced |= {key for key, row in masses.items() if row["precedes"]}
    (last,) = (row for key, row in masses.items() if key not in replaced)
    (held,) = _current(engine)
    assert held is not None
    assert (last["missing_reason"], masses[held]["original_value"]) == ("source_empty", "2000")
    (fact,) = (row for row in stored["canonical_facts"] if row["knowledge_to"] is None)
    (item,) = (row for row in stored["review_items"] if row["item_id"] == fact["review_item_id"])
    assert item["kind"] == "empty_claim"
    journal = Journal(tmp_path).path
    events = journal.read_bytes()
    for _ in range(2):
        assert main(["--json", "db", "rebuild"]) == 0
        assert _stored(engine) == stored
        assert journal.read_bytes() == events


@pytest.mark.parametrize("order", tuple(permutations(REPEATED)))
def test_every_order_of_a_repeated_value_is_restored_with_that_value(
    engine: sa.Engine, load: Load, tmp_path: Path, order: tuple[datetime, ...]
) -> None:
    for instant in order:
        load(instant, REPEATED[instant])
    stored, masses = _stored(engine), _masses(engine)
    (held,) = _current(engine)
    assert held is not None
    # The page of March states the mass, although that of January stated it first.
    assert (masses[held]["original_value"], masses[held]["observed_at"]) == ("1000", MARCH)
    assert sorted(row["original_value"] for row in masses.values()) == ["1000", "1000", "2000"]
    journal = Journal(tmp_path).path
    events = journal.read_bytes()
    for _ in range(2):
        assert main(["--json", "db", "rebuild"]) == 0
        assert _stored(engine) == stored
        assert journal.read_bytes() == events


@pytest.fixture
def withdraw(load: Load, tmp_path: Path) -> Callable[[str], None]:
    """Purge what expired when the page of a run did."""
    policy = tmp_path / "retention.json"
    policy.write_text(json.dumps({"purge_scopes": [SOURCE.replace(":", ".")]}), encoding="ascii")

    def run(run_id: str) -> None:
        cutoff = _expiry(Archive.configured(), run_id)
        command = ["raw", "enforce-retention", "--policy", str(policy), "--at", cutoff]
        assert main(["--json", *command]) == 0

    return run


def test_a_rebuild_keeps_the_empty_statement_when_the_late_page_is_withdrawn(
    engine: sa.Engine, load: Load, withdraw: Callable[[str], None]
) -> None:
    """The change set of the late page made that claim, and the page cannot replay."""
    load(MARCH)
    withdraw(load(JANUARY))
    (empty,) = _masses(engine).values()
    assert (empty["change_kind"], [empty["supersedes"]]) == ("emptied", _withdrawn_masses(engine))
    assert _current(engine) == []
    _rebuilds_give(engine, _stored(engine))


def test_an_empty_statement_of_a_withdrawn_page_is_withdrawn_when_a_late_value_needs_it(
    engine: sa.Engine, load: Load, withdraw: Callable[[str], None]
) -> None:
    """The claim cites the page of March, which is gone when the page of January arrives."""
    withdraw(load(MARCH))
    load(JANUARY)
    (empty,) = _withdrawn_masses(engine)
    (value,) = _masses(engine).values()
    assert value["change_kind"] == "added", "the empty statement has a place and no content"
    status = {row["claim_key"]: row for row in _stored(engine)["claim_evidence_status"]}
    assert status[empty]["status"] == "evidence_tombstoned"
    assert _current(engine) == [], "the source left the field empty after this value"
    _rebuilds_give(engine, _stored(engine))


@pytest.mark.parametrize("gone", tuple(REPEATED))
def test_a_rebuild_without_the_pages_up_to_an_instant_keeps_the_result(
    engine: sa.Engine, load: Load, withdraw: Callable[[str], None], gone: datetime
) -> None:
    """The page of February arrives last. The pages expire in the order of their captures."""
    runs = {instant: load(instant, REPEATED[instant]) for instant in (JANUARY, MARCH, FEBRUARY)}
    withdraw(runs[gone])
    masses = _masses(engine)
    assert all(row["observed_at"] > gone for row in masses.values())
    assert _current(engine) == ([] if gone == MARCH else [_stated_at(masses, MARCH)])
    _rebuilds_give(engine, _stored(engine))


def _withdrawn_masses(engine: sa.Engine) -> list[str]:
    rows = _stored(engine)["withdrawn_claims"]
    return [row["claim_key"] for row in rows if row["field_id"] == MASS]


def _rebuilds_give(engine: sa.Engine, stored: dict[str, list[dict[str, Any]]]) -> None:
    for _ in range(2):
        assert main(["--json", "db", "rebuild"]) == 0
        assert _stored(engine) == stored


def _stated_at(masses: dict[str, dict[str, Any]], instant: datetime) -> str:
    """The claim that a page made. One that renews a withdrawn claim stands in an earlier place."""
    stated = {key: row for key, row in masses.items() if row["renews"] is None}
    (key,) = (key for key, row in stated.items() if row["observed_at"] == instant)
    return key


def test_a_late_value_before_a_withdrawn_repeat_does_not_become_current(
    engine: sa.Engine, load: Load, withdraw: Callable[[str], None]
) -> None:
    """Both pages with the mass of March are gone, so no claim can state it after that of February."""
    load(JANUARY, REPEATED[JANUARY])
    withdraw(load(MARCH, REPEATED[MARCH]))
    load(FEBRUARY, REPEATED[FEBRUARY])
    assert (_masses(engine), _current(engine)) == ({}, [])
    _rebuilds_give(engine, _stored(engine))
