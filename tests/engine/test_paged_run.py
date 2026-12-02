"""Paged listings load completely or partially without moving the cursor past a gap."""

from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa

from kn.engine import runner
from kn.engine.state import CHECKPOINTS, state_table
from tests.engine.conftest import ProfileFile, Reply, Site, build_database
from tests.engine.test_mapped_run import RECORDS, body, claims_by_field, configure
from tests.engine.test_snapshot import forbid_network, invoke, rows


def paged(profile: ProfileFile, site: Site, pages: list[Reply]) -> None:
    configure(profile)
    profile.config["access"]["pagination"] = {"strategy": "next_link", "response_field": "next"}
    profile.config["access"]["request_budget"]["max_requests"] = 10
    profile.save()
    site.routes["/snapshot"] = pages[:1]
    for number, reply in enumerate(pages[1:], 2):
        site.routes[f"/snapshot?page={number}"] = [reply]


def json_reply(records: list[dict[str, Any]], **members: Any) -> Reply:
    return Reply(body=body(records, **members), headers={"Content-Type": "application/json"})


def test_pages_load_together_and_a_partial_listing_keeps_the_cursor(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = json_reply(RECORDS[:2], next="/snapshot?page=2")
    paged(profile, site, [first, json_reply(RECORDS[3:])])
    complete = invoke(profile, caplog)
    assert (complete["status"], complete["record_count"], complete["checkpoint_revision"]) == (
        "success",
        3,
        1,
    )
    assert runner.Archive.configured().verify()["captures"] == 2

    changed = [{**RECORDS[1], "name": "Sich-2M"}, RECORDS[0]]
    paged(profile, site, [json_reply(changed, next="/snapshot?page=2"), Reply(body=b"{")])
    partial = invoke(profile, caplog)
    assert (partial["status"], partial["error_code"], partial["checkpoint_revision"]) == (
        "partial",
        "payload_invalid",
        1,
    )
    assert partial["quality"]["conditions"] == ["pagination_incomplete"]
    names = {row["value_text"] for row in claims_by_field(engine)["fixture.record.name"]}
    assert "Sich-2M" in names
    (checkpoint,) = rows(engine, state_table(CHECKPOINTS))
    assert checkpoint["run_id"] == complete["run_id"]

    paged(profile, site, [json_reply(RECORDS[:2], next="/snapshot?page=2"), Reply(status=404)])
    profile.config["access"]["request_budget"]["max_requests"] = 2
    profile.save()
    exhausted = invoke(profile, caplog)
    assert (exhausted["status"], exhausted["error_code"]) == ("partial", "budget_exhausted")

    # Replay checks the profile digest of the original capture.
    profile.config["access"]["request_budget"]["max_requests"] = 10
    profile.save()
    monkeypatch.setattr("kn.engine.http.network.address_for", forbid_network)
    build_database(engine, tmp_path)
    # Replay restores archived runs in capture order, as after any development rebuild.
    restored = invoke(profile, caplog, "--archive-run-id", complete["run_id"])
    assert (restored["status"], restored["checkpoint_revision"]) == ("success", 1)
    replayed = invoke(profile, caplog, "--archive-run-id", partial["run_id"])
    assert (replayed["status"], replayed["error_code"], replayed["checkpoint_revision"]) == (
        "partial",
        "payload_invalid",
        1,
    )


def test_a_next_link_to_another_origin_stops_the_listing(
    engine: sa.Engine, site: Site, profile: ProfileFile, caplog: pytest.LogCaptureFixture
) -> None:
    target = f"https://mirror.localhost:{site.port}/snapshot?page=2"
    paged(profile, site, [json_reply(RECORDS[:2], next=target)])
    profile.config["access"]["allowed_hosts"].append("mirror.localhost")
    profile.save()
    result = invoke(profile, caplog)
    assert (result["status"], result["error_code"]) == ("partial", "permission_denied")
    assert rows(engine, state_table(CHECKPOINTS)) == []
