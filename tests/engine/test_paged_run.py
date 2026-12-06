"""Paged listings load completely or partially without moving the cursor past a gap."""

from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa

from kn.engine import runner
from kn.engine.state import ATTEMPTS, BATCHES, CHECKPOINTS, ERRORS, state_table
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
    cursor_token = checkpoint["cursor_token"]

    paged(profile, site, [json_reply(RECORDS[:2], next="/snapshot?page=2"), Reply(status=404)])
    profile.config["access"]["request_budget"]["max_requests"] = 2
    profile.save()
    exhausted = invoke(profile, caplog)
    assert (exhausted["status"], exhausted["error_code"]) == ("partial", "budget_exhausted")

    claims = claims_by_field(engine)
    # Rebuild has both retained profiles, even though the operator switches back to the first one.
    profile.config["access"]["request_budget"]["max_requests"] = 10
    profile.save()
    monkeypatch.setattr("kn.engine.http.network.address_for", forbid_network)
    build_database(engine, tmp_path)
    assert claims_by_field(engine) == claims
    complete_id, partial_id, exhausted_id = (
        result["run_id"] for result in (complete, partial, exhausted)
    )
    batches = rows(engine, state_table(BATCHES), "loaded_at")
    assert [batch["archive_run_id"] for batch in batches] == [complete_id, partial_id, exhausted_id]
    attempts = {row["run_id"]: row for row in rows(engine, state_table(ATTEMPTS))}
    errors = {row["run_id"]: row["error_code"] for row in rows(engine, state_table(ERRORS))}
    assert [attempts[batch["run_id"]]["status"] for batch in batches] == [
        "success",
        "partial",
        "partial",
    ]
    assert errors[batches[1]["run_id"]] == "payload_invalid"
    (checkpoint,) = rows(engine, state_table(CHECKPOINTS))
    assert checkpoint["run_id"] == batches[0]["run_id"]
    assert (checkpoint["revision"], checkpoint["cursor_token"]) == (1, cursor_token)
    assert invoke(profile, caplog, "--archive-run-id", complete_id)["status"] == "skipped"
    assert invoke(profile, caplog, "--archive-run-id", partial_id)["status"] == "skipped"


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


def test_malformed_cursor_container_keeps_listing_partial_on_rebuild(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    paged(profile, site, [json_reply(RECORDS[:2], paging="unavailable")])
    profile.config["access"]["pagination"] = {
        "strategy": "cursor",
        "response_field": "paging.cursor",
        "parameter": "after",
    }
    profile.save()
    result = invoke(profile, caplog)
    assert (result["status"], result["error_code"], result["record_count"]) == (
        "partial",
        "payload_invalid",
        2,
    )
    assert rows(engine, state_table(CHECKPOINTS)) == []
    claims = claims_by_field(engine)
    monkeypatch.setattr("kn.engine.http.network.address_for", forbid_network)
    build_database(engine, tmp_path)
    assert claims_by_field(engine) == claims
    assert rows(engine, state_table(CHECKPOINTS)) == []
    assert rows(engine, state_table(ATTEMPTS))[0]["status"] == "partial"


def test_unreadable_compressed_page_preserves_the_committed_prefix(
    engine: sa.Engine, site: Site, profile: ProfileFile, caplog: pytest.LogCaptureFixture
) -> None:
    first = json_reply(RECORDS[:2], next="/snapshot?page=2")
    second = Reply(
        body=b"not gzip", headers={"Content-Type": "application/json", "Content-Encoding": "gzip"}
    )
    paged(profile, site, [first, second])
    result = invoke(profile, caplog)
    assert (result["status"], result["error_code"], result["record_count"]) == (
        "partial",
        "payload_invalid",
        2,
    )
    assert runner.Archive.configured().verify()["captures"] == 1
    assert rows(engine, state_table(CHECKPOINTS)) == []


@pytest.mark.parametrize(
    ("following", "count", "error"),
    [
        (Reply(status=410), 2, "payload_invalid"),
        (json_reply(RECORDS[3:], cursor="used"), 3, "integrity_lost"),
    ],
)
def test_lost_or_repeated_cursor_loads_the_prefix_without_advancing(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    following: Reply,
    count: int,
    error: str,
) -> None:
    paged(profile, site, [json_reply(RECORDS[:2], cursor="used")])
    profile.config["access"]["pagination"] = {
        "strategy": "cursor",
        "response_field": "cursor",
        "parameter": "after",
    }
    profile.save()
    site.routes["/snapshot?after=used"] = [following]
    result = invoke(profile, caplog)
    assert site.requests == 2
    assert site.hits[-1][0] == "/snapshot?after=used"
    assert (result["status"], result["record_count"], result["error_code"]) == (
        "partial",
        count,
        error,
    )
    assert rows(engine, state_table(CHECKPOINTS)) == []
