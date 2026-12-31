"""The same content before and after an expiry, an ended source rule and a purge."""

import json
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa

from kn import operations
from kn.cli import main
from kn.db import rebuild
from kn.engine import retention, runner
from kn.engine.replay import replay_archive
from kn.engine.state import ATTEMPTS, state_table
from tests.engine.conftest import ProfileFile, Site
from tests.engine.recapture_support import ENDED, PURGE, SCOPE, Source
from tests.engine.test_curated_run import configure_curated
from tests.engine.test_mapped_run import RECORDS, body, configure, policy_contract
from tests.engine.test_snapshot import invoke, rows

OBSERVATIONS = "domains/space/curation/observations.json"


@pytest.fixture(params=["http", "curated"])
def source(
    request: pytest.FixtureRequest,
    engine: sa.Engine,
    profile: ProfileFile,
    site: Site,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> Source:
    for module in (runner, retention):
        monkeypatch.setattr(module, "deployed_contracts", policy_contract)
    monkeypatch.setattr("kn.engine.curated.runner.deployed_contracts", policy_contract)
    monkeypatch.setattr(operations, "engine_from_env", lambda role="reader": engine)
    # The tables of the fixture contract are not deployed; only its selection policy counts.
    monkeypatch.setattr(
        rebuild,
        "replay_archive",
        lambda connection, data_dir, _: replay_archive(connection, data_dir, policy_contract()),
    )
    if request.param == "http":
        configure(profile)

        def state(mass: int) -> None:
            site.body = body([RECORDS[0], {**RECORDS[1], "mass": mass}])

        def show(masses: Sequence[int | str]) -> None:
            site.body = body([{**RECORDS[1], "mass": mass} for mass in masses])
    else:
        monkeypatch.chdir(tmp_path)
        configure_curated(profile, tmp_path)
        path = tmp_path / OBSERVATIONS
        record: dict[str, Any] = json.loads(path.read_text(encoding="ascii"))["records"][0]

        def state(mass: int) -> None:
            show([mass])

        def show(masses: Sequence[int | str]) -> None:
            records = [{**record, "mass": mass} for mass in masses]
            path.write_text(json.dumps({"records": records}), encoding="ascii")

    return Source(engine, tmp_path, caplog, profile, state, show)


def _tomorrow(days: int = 1) -> str:
    return (datetime.now(UTC) + timedelta(days=days)).isoformat()


def test_a_new_capture_of_expired_content_restores_its_values(source: Source) -> None:
    first = source.run(100000)
    before = {row["claim_key"] for row in source.tables()["claims"]}
    assert source.masses() == [("100000", first["run_id"])]
    source.sweep(until=1)
    assert source.tables()["claims"] == [] and source.masses() == []
    again = source.run()
    assert again["status"] == first["status"] and again["claim_count"] == first["claim_count"]
    assert source.masses() == [("100000", again["run_id"])]
    after = source.tables()
    assert before.isdisjoint(row["claim_key"] for row in after["claims"])
    assert source.run()["status"] == "not_modified"
    assert source.tables() == after
    source.rebuilds_give_the_same()


def test_a_value_stays_while_an_unchanged_page_is_kept(source: Source) -> None:
    source.run(100000)
    unchanged = source.run()
    assert unchanged["status"] == "not_modified"
    assert source.sweep(until=1)["copies_loaded"] == 1
    assert source.masses() == [("100000", unchanged["run_id"])]
    left = source.tables()
    assert source.sweep(until=1)["copies_loaded"] == 0
    assert source.run()["status"] == "not_modified"
    assert source.tables() == left
    source.rebuilds_give_the_same()


def test_a_rebuild_leaves_a_kept_page_to_the_next_sweep(
    source: Source, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The sweep stops after the first page was withdrawn and before it changed the database."""

    def interrupt(*args: object) -> None:
        raise KeyboardInterrupt

    source.run(100000)
    unchanged = source.run()
    with monkeypatch.context() as patch:
        patch.setattr(retention, "withdraw", interrupt)
        with pytest.raises(KeyboardInterrupt):
            source.sweep(until=1)
    journal = source.journal()
    for _ in range(2):
        assert main(["--json", "db", "rebuild"]) == 0
        assert source.tables()["claims"] == []
        assert source.journal() == journal
    assert source.sweep()["copies_loaded"] == 1
    assert source.masses() == [("100000", unchanged["run_id"])]
    source.rebuilds_give_the_same()


def test_a_kept_page_keeps_an_earlier_value_after_a_change(source: Source) -> None:
    source.run(100000)
    unchanged = source.run()
    changed = source.run(200000)
    source.sweep(until=1)
    assert source.masses() == [("200000", changed["run_id"])]
    held = {row["original_value"]: row for row in source.tables()["claims"]}
    assert source.run_of(held["100000"]["evidence_id"]) == unchanged["run_id"]
    assert source.run()["status"] == "not_modified"
    source.rebuilds_give_the_same()


def test_a_page_that_returns_to_expired_content_states_it_again(source: Source) -> None:
    source.run(100000)
    source.run(200000)
    source.sweep(until=2)
    again = source.run(100000)
    assert source.masses() == [("100000", again["run_id"])]
    source.rebuilds_give_the_same()


def test_an_ended_source_is_not_read_until_its_rule_ends(source: Source, site: Site) -> None:
    source.run(100000)
    source.sweep(policy=ENDED)
    left, requests = source.tables(), site.requests
    attempts = len(rows(source.engine, state_table(ATTEMPTS)))
    # An ordinary sweep leaves the rule in force.
    for _ in range(2):
        refused = invoke(source.profile, source.caplog, exit_code=1)["error"]
        assert (refused["code"], refused["rule"]) == ("E_SOURCE_CONFIG", "retentionEnded")
        source.sweep()
    assert (source.tables(), site.requests) == (left, requests)
    assert len(rows(source.engine, state_table(ATTEMPTS))) == attempts
    source.rebuilds_give_the_same()
    source.sweep(policy={})
    again = source.run()
    assert source.masses() == [("100000", again["run_id"])]
    source.rebuilds_give_the_same()


def test_purged_content_stays_out_and_each_run_reports_it(source: Source) -> None:
    source.run(100000)
    source.sweep(until=1, policy=PURGE)
    for _ in range(2):
        left = None if len(source.runs) == 1 else source.tables()
        result = source.run()
        assert (result["status"], result["claim_count"]) == ("partial", 0)
        assert "content_purged" in result["quality"]["conditions"]
        assert source.masses() == [] and source.tables()["claims"] == []
        assert left is None or source.tables() == left
    source.rebuilds_give_the_same()
    # The other values of the page are still the purged ones.
    changed = source.run(200000)
    assert (changed["status"], changed["claim_count"]) == ("partial", 1)
    assert source.masses() == [("200000", changed["run_id"])]
    source.rebuilds_give_the_same()


def test_purged_content_returns_from_the_date_of_a_readmitting_rule(source: Source) -> None:
    source.run(100000)
    source.sweep(until=1, policy=PURGE)
    source.run()
    source.sweep(policy={"readmit": {SCOPE: _tomorrow()}})
    assert source.run()["status"] == "partial" and source.masses() == []
    source.sweep(policy={"readmit": {SCOPE: _tomorrow(-1)}})
    again = source.run()
    assert source.masses() == [("100000", again["run_id"])]
    after = source.tables()
    assert source.run()["status"] == "not_modified"
    assert source.tables() == after
    source.rebuilds_give_the_same()


def test_a_sweep_does_not_bring_back_purged_content_from_an_unchanged_page(
    source: Source,
) -> None:
    source.run(100000)
    source.sweep(until=1, policy=PURGE)
    source.run()
    source.run()
    source.sweep(until=2)
    assert source.masses() == [] and source.tables()["claims"] == []
    assert source.run()["status"] == "partial"
    source.rebuilds_give_the_same()
