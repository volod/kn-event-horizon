"""Exercise durable request reservations through CLI, archive, and PostgreSQL."""

import asyncio
import json
import logging
import time

import pytest
import sqlalchemy as sa

from kn.cli import main
from kn.engine.http.client import Fetcher
from kn.engine.http.usage import RequestUsage
from kn.engine.state import ATTEMPTS, CHECKPOINTS, HTTP_REQUESTS, state_table
from kn.sources import status
from tests.engine.conftest import ProfileFile, Reply, Site
from tests.engine.test_snapshot import invoke, rows


def test_second_run_is_refused_inside_a_source_rate_window(
    engine: sa.Engine, site: Site, profile: ProfileFile, caplog: pytest.LogCaptureFixture
) -> None:
    profile.config["access"]["rate_limit"] = {"requests": 2, "per_seconds": 60}
    profile.save()
    assert invoke(profile, caplog)["status"] == "success"
    blocked = invoke(profile, caplog, exit_code=1)
    assert (blocked["error_code"], blocked["requests_used"]) == ("rate_limited", 0)
    assert [path for path, _ in site.hits] == ["/robots.txt", "/snapshot"]
    assert len(rows(engine, state_table(HTTP_REQUESTS))) == 2
    assert len(rows(engine, state_table(CHECKPOINTS))) == 1


def test_retry_after_survives_a_run_boundary(
    engine: sa.Engine, site: Site, profile: ProfileFile, caplog: pytest.LogCaptureFixture
) -> None:
    profile.config["access"]["request_budget"]["max_requests"] = 5
    profile.save()
    site.routes["/snapshot"] = [Reply(status=429, headers={"Retry-After": "60"})]
    limited = invoke(profile, caplog, exit_code=1)
    assert (limited["error_code"], limited["requests_used"]) == ("rate_limited", 2)
    blocked = invoke(profile, caplog, exit_code=1)
    assert (blocked["error_code"], blocked["requests_used"]) == ("rate_limited", 0)
    assert [path for path, _ in site.hits] == ["/robots.txt", "/snapshot"]


def test_429_is_retried_within_the_request_budget(
    engine: sa.Engine, site: Site, profile: ProfileFile, caplog: pytest.LogCaptureFixture
) -> None:
    profile.config["access"]["request_budget"]["max_requests"] = 3
    profile.save()
    site.routes["/snapshot"] = [
        Reply(status=429, headers={"Retry-After": "0"}),
        Reply(body=site.body, headers={"Content-Type": "application/json"}),
    ]
    result = invoke(profile, caplog)
    assert (result["status"], result["requests_used"]) == ("success", 3)
    assert [path for path, _ in site.hits] == ["/robots.txt", "/snapshot", "/snapshot"]


def test_interrupted_robots_request_counts_against_the_logical_run_and_status(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    check_robots = Fetcher._check_robots

    async def stop_after_robots(fetcher: Fetcher, url) -> None:
        await check_robots(fetcher, url)
        raise KeyboardInterrupt

    monkeypatch.setattr(status, "engine_from_env", lambda: engine)
    with monkeypatch.context() as patch:
        patch.setattr(Fetcher, "_check_robots", stop_after_robots)
        with pytest.raises(KeyboardInterrupt):
            invoke(profile, caplog)
    assert [path for path, _ in site.hits] == ["/robots.txt"]
    assert _read_status(profile, caplog)["requests_used"] == 1
    resumed = invoke(profile, caplog, exit_code=1)
    assert (resumed["attempt"], resumed["error_code"], resumed["requests_used"]) == (
        2,
        "budget_exhausted",
        2,
    )
    history = rows(engine, state_table(ATTEMPTS), "attempt")
    assert [attempt["requests_used"] for attempt in history] == [1, 1]
    health = _read_status(profile, caplog)
    assert (health["requests_used"], health["request_budget"], health["bytes_received"]) == (
        2,
        2,
        0,
    )
    assert [path for path, _ in site.hits] == ["/robots.txt", "/robots.txt"]


def test_body_bytes_and_requests_survive_interruption_before_archive_publication(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(status, "engine_from_env", lambda: engine)
    with monkeypatch.context() as patch:
        patch.setattr("kn.engine.captures._check_payload", interrupt)
        with pytest.raises(KeyboardInterrupt):
            invoke(profile, caplog)
    before = _read_status(profile, caplog)
    assert (before["state"], before["requests_used"], before["bytes_received"]) == (
        "unfinished",
        2,
        len(site.body),
    )
    resumed = invoke(profile, caplog, exit_code=1)
    assert (resumed["error_code"], resumed["requests_used"], resumed["bytes_received"]) == (
        "budget_exhausted",
        2,
        len(site.body),
    )
    assert [path for path, _ in site.hits] == ["/robots.txt", "/snapshot"]


def _read_status(profile: ProfileFile, caplog: pytest.LogCaptureFixture) -> dict:
    caplog.set_level(logging.INFO, logger="kn.operator")
    assert main(["--json", "source", "status", str(profile.path)]) == 0
    return json.loads(caplog.records[-1].message)["source_status"]


def test_resolution_timeout_ends_the_attempt_before_a_request(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def pending(host: str, port: int, retry: int = 0) -> str:
        await asyncio.sleep(5)
        raise AssertionError("resolution should be cancelled")

    profile.config["access"]["request_budget"]["timeout_seconds"] = 1
    profile.save()
    monkeypatch.setattr("kn.engine.http.network.address_for", pending)
    result = invoke(profile, caplog, exit_code=1)
    assert (result["error_code"], result["requests_used"]) == ("transient_network", 0)
    assert site.hits == []
    assert rows(engine, state_table(CHECKPOINTS)) == []


@pytest.mark.parametrize("end", ["reset", "time"])
def test_a_run_keeps_the_page_when_its_exchange_ends_after_the_last_byte(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    end: str,
) -> None:
    """The time can end while the run stores how many bytes it read."""
    received = RequestUsage.received

    def interrupted(usage: RequestUsage, size: int) -> None:
        received(usage, size)
        if end == "reset":
            site.await_reset()
        else:
            time.sleep(1.1)

    if end == "reset":
        site.routes["/snapshot"] = [
            Reply(
                body=site.body,
                headers={"Content-Type": "application/json"},
                reset_after=len(site.body),
            )
        ]
    profile.config["access"]["request_budget"]["timeout_seconds"] = 1
    profile.save()
    monkeypatch.setattr(RequestUsage, "received", interrupted)
    result = invoke(profile, caplog)
    assert (result["status"], result["claim_count"]) == ("success", 3)
    assert (result["requests_used"], result["bytes_received"]) == (2, len(site.body))
    assert len(rows(engine, state_table(CHECKPOINTS))) == 1
