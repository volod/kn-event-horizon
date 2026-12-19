"""What an instance run refuses, how it fails, and how it reads only what changed."""

import json
import ssl
from collections.abc import Callable
from typing import Any

import httpx
import pytest
import sqlalchemy as sa

from kn.cli import main
from kn.contracts.diagnostics import ContractError
from kn.engine.state import ATTEMPTS, CHECKPOINTS, HTTP_REQUESTS, state_table
from kn.evidence import ranking
from kn.interchange.inventree.imports import load as import_load
from kn.interchange.ledger.errors import LedgerError
from tests.interchange.inventree.import_support import (
    INSTANCE,
    ProfileFile,
    claims,
    current_ledger,
    objects,
    rows,
    run,
)
from tests.interchange.inventree.instance_site import InstanceSite

type Runner = Callable[..., dict[str, Any]]


@pytest.fixture
def imported(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
) -> Runner:
    return lambda *arguments, **options: run(instance_profile, caplog, *arguments, **options)


def _loaded_nothing(engine: sa.Engine, profile: ProfileFile) -> bool:
    checkpoints = rows(engine, sa.select(state_table(CHECKPOINTS)))
    return not (claims(engine) or objects(engine) or checkpoints or current_ledger(profile).owners)


def test_a_profile_that_is_not_admitted_sends_no_request(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refused(rule: str) -> None:
        error = imported(exit_code=1)["error"]
        assert (error["code"], error["rule"]) == ("E_SOURCE_CONFIG", rule)

    monkeypatch.setenv("KN_INVENTREE_URL", "http://inventree-test.localhost:28443")
    refused("instanceAccess")
    monkeypatch.delenv("KN_INVENTREE_URL")
    with monkeypatch.context() as patch:
        patch.setattr(ranking.RankTable, "read", classmethod(lambda _cls: ranking.RankTable()))
        refused("sourceRank")
    instance_profile.config["parse"]["schema_fingerprint"] = "0" * 64
    instance_profile.save()
    refused("instanceProfile")
    assert instance_site.requests == []
    assert rows(import_engine, sa.select(state_table(ATTEMPTS))) == []


def test_a_changed_owner_is_refused_before_a_request(
    instance_profile: ProfileFile, instance_site: InstanceSite, imported: Runner
) -> None:
    imported()
    requests = len(instance_site.requests)
    change = {"resource": "company", "field_id": "organization.name", "owner": "counterpart"}
    instance_profile.config["exchange"]["field_ownership"] = [change]
    instance_profile.save()
    assert imported(exit_code=1)["error"]["rule"] == "ownership"
    assert len(instance_site.requests) == requests


def test_drift_of_a_mapped_field_stops_before_any_list(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    del instance_site.openapi["components"]["schemas"]["Company"]["properties"]["name"]
    result = imported(exit_code=1)
    assert (result["status"], result["error_code"]) == ("failed", "schema_drift")
    assert "schema diff" in result["hint"]
    assert set(instance_site.paths()) == {"/api/", "/api/schema/"}
    assert _loaded_nothing(import_engine, instance_profile)


def _answer(status: int, **headers: str) -> httpx.Response:
    return httpx.Response(status, headers=headers, content=iter([b"{}"]))


def _untrusted(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("tls", request=request) from ssl.SSLCertVerificationError("bad")


@pytest.mark.parametrize(
    ("planted", "code"),
    [
        (_untrusted, "permission_denied"),
        (lambda _request: _answer(401), "auth_failed"),
        (lambda _request: _answer(403), "permission_denied"),
        (lambda _request: _answer(429, **{"Retry-After": "86400"}), "rate_limited"),
        (lambda _request: _answer(200), "payload_invalid"),
        (lambda _request: _answer(302, Location="https://example.com/"), "payload_invalid"),
    ],
    ids=["certificate", "token", "role", "throttled", "shape", "redirect"],
)
def test_a_failure_in_the_middle_loads_nothing(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
    planted: Callable[[httpx.Request], httpx.Response],
    code: str,
) -> None:
    instance_site.before = lambda request: (
        planted(request) if request.url.path == "/api/company/price-break/" else None
    )
    result = imported(exit_code=1)
    assert result["error_code"] == code
    assert result["hint"]
    assert _loaded_nothing(import_engine, instance_profile)
    instance_site.before = lambda _request: None
    if code != "rate_limited":
        assert imported()["status"] == "success", "the next run starts over"


def test_a_transient_failure_is_retried_within_the_budget(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    failures = [503, 429]

    def flaky(request: httpx.Request) -> httpx.Response | None:
        if request.url.path == "/api/part/" and failures:
            return _answer(failures.pop(), **{"Retry-After": "0"})
        return None

    instance_site.before = flaky
    result = imported()
    assert (result["status"], failures) == ("success", [])
    assert result["requests_used"] == len(instance_site.requests) == 35
    reserved = rows(import_engine, sa.select(state_table(HTTP_REQUESTS)))
    assert len(reserved) == 35


def test_a_spent_budget_blocks_the_run(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    instance_profile.config["access"]["request_budget"]["max_requests"] = 20
    instance_profile.save()
    result = imported(exit_code=1)
    assert (result["status"], result["error_code"]) == ("blocked", "budget_exhausted")
    assert len(instance_site.requests) == 20
    assert _loaded_nothing(import_engine, instance_profile)


def test_a_refused_ledger_batch_leaves_the_attempt_for_the_next_run(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    imported: Runner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(*_args: object) -> None:
        raise LedgerError((ContractError(("bindings", 0), "reference", "planted"),))

    with monkeypatch.context() as patch:
        patch.setattr(import_load.ledger, "record", refuse)
        assert imported(exit_code=1)["error"]["rule"] == "reference"
    (attempt,) = rows(import_engine, sa.select(state_table(ATTEMPTS)))
    assert (attempt["status"], claims(import_engine)) == (None, [])
    result = imported()
    assert (result["status"], result["attempt"], result["claim_count"]) == ("success", 2, 130)
    assert result["run_id"] == attempt["run_id"]


def test_small_pages_give_the_same_import(
    instance_profile: ProfileFile, instance_site: InstanceSite, imported: Runner
) -> None:
    instance_profile.config["access"]["pagination"]["page_size"] = 2
    instance_profile.save()
    result = imported()
    assert (result["status"], result["claim_count"]) == ("success", 130)
    assert instance_site.paths()["/api/company/price-break/"] == 5
    queries = {tuple(sorted(r.url.params)) for r in instance_site.requests if r.url.params}
    assert queries == {("limit", "offset"), ("limit", "offset", "tags")}


def test_an_update_cursor_reads_only_what_changed(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    for resource in ("supplier_part", "parameter"):
        for item in instance_site.objects[resource]:
            item["updated"] = f"2026-12-{item['pk']:02d} 09:00"
    instance_profile.config["access"]["pagination"]["page_size"] = 2
    instance_profile.config["cursor"] = {
        "strategy": "updated_since",
        "field": "updated",
        "overlap_seconds": 3600,
        "backfill_namespace": "history",
    }
    instance_profile.save()
    first = imported()
    assert (first["status"], first["claim_count"]) == ("success", 130)
    instance_site.requests.clear()
    changed = instance_site.one("supplier_part", 2)
    changed.update(packaging="Tape and reel", updated="2026-12-10 10:00")
    instance_site.delete("supplier_part", 1)
    instance_site.delete("part", 4)
    result = imported()
    assert instance_site.paths()["/api/company/part/"] == 2, "it stops at the last seen change"
    listing = next(r for r in instance_site.requests if r.url.path == "/api/company/part/")
    assert listing.url.params["ordering"] == "-updated"
    # A new variant for the new packaging, and the packaging and variant of the offer.
    assert result["claim_count"] == 4
    # An update cursor cannot see the deleted supplier part. The full part listing can.
    assert result["exchange"]["counterpart_missing"] == ["part:4"]
    report = instance_profile.report(result["run_id"])
    assert "part" in report["complete"] and "supplier_part" not in report["complete"]

    instance_profile.config["cursor"] = {
        "strategy": "snapshot_hash",
        "backfill_namespace": "history",
    }
    instance_profile.save()
    assert imported()["exchange"]["counterpart_missing"] == ["supplier_part:1"]


def test_the_text_output_names_what_needs_attention(
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
    caplog: pytest.LogCaptureFixture,
) -> None:
    imported()
    instance_site.delete("part", 4)
    assert main(["source", "run", str(instance_profile.path)]) == 0
    text = caplog.records[-1].message
    assert "counterpart missing: part:4" in text
    assert f"exchange/{INSTANCE}/" in text
    assert json.dumps(text).isascii()
