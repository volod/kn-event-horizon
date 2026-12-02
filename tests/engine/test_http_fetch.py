"""Drive fetch policy, safe recording, and conditional requests over fixture HTTPS."""

import gzip
import logging
import socket
import zlib
from collections.abc import Callable
from pathlib import Path
from secrets import token_urlsafe

import pytest
import sqlalchemy as sa

from kn.engine import runner
from kn.engine.state import CHECKPOINTS, state_table
from tests.engine.conftest import ProfileFile, Reply, Site
from tests.engine.test_snapshot import invoke, rows

JSON = {"Content-Type": "application/json"}


def test_robots_disallow_never_contacts_the_snapshot(
    engine: sa.Engine, site: Site, profile: ProfileFile, caplog: pytest.LogCaptureFixture
) -> None:
    site.routes["/robots.txt"] = [
        Reply(body=b"User-agent: *\nDisallow: /snapshot\n", headers={"Content-Type": "text/plain"})
    ]
    refused = invoke(profile, caplog, exit_code=1)
    assert (refused["error_code"], refused["requests_used"]) == ("permission_denied", 1)
    assert [path for path, _ in site.hits] == ["/robots.txt"]
    assert rows(engine, state_table(CHECKPOINTS)) == []


@pytest.mark.parametrize(
    "target", ["denied.localhost", "private.localhost", "wrong-cert.localhost"]
)
def test_host_dns_and_tls_checks_precede_the_redirect_request(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    target: str,
) -> None:
    lookups = []

    def addresses(host, port, **kwargs):
        lookups.append(host)
        return [
            (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("8.8.8.8", port)),
            (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("127.0.0.1", port)),
        ]

    monkeypatch.setattr(socket, "getaddrinfo", addresses)
    profile.config["access"].update(
        allowed_hosts=["fixture.localhost", "private.localhost", "wrong-cert.localhost"],
        redirect_policy="allowlisted",
    )
    profile.config["access"]["request_budget"]["max_requests"] = 5
    profile.save()
    site.routes["/snapshot"] = [
        Reply(302, headers={"Location": f"https://{target}:{site.port}/denied"})
    ]
    result = invoke(profile, caplog, exit_code=1)
    assert (result["status"], result["error_code"]) == ("blocked", "permission_denied")
    assert result["requests_used"] == (3 if target == "wrong-cert.localhost" else 2)
    assert lookups == (["private.localhost"] if target == "private.localhost" else [])
    assert [path for path, _ in site.hits] == ["/robots.txt", "/snapshot"]


@pytest.mark.parametrize(
    ("reply", "decoded_limit", "expected"),
    [
        (Reply(body=b"x" * 2048, headers=JSON), 1024, "budget_exhausted"),
        (
            Reply(body=gzip.compress(b"x" * 2048), headers={**JSON, "Content-Encoding": "gzip"}),
            1024,
            "budget_exhausted",
        ),
        (
            Reply(body=b"broken", headers={**JSON, "Content-Encoding": "gzip"}),
            1024,
            "payload_invalid",
        ),
        (Reply(body=b"<html>", headers={"Content-Type": "text/html"}), 1024, "payload_invalid"),
        (Reply(body=b"not JSON", headers=JSON), 1024, "payload_invalid"),
        (Reply(status=403), 1024, "permission_denied"),
        (Reply(status=304), 1024, "payload_invalid"),
    ],
)
def test_hostile_response_stops_without_advancing(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    reply: Reply,
    decoded_limit: int,
    expected: str,
) -> None:
    profile.config["access"]["request_budget"].update(
        max_response_bytes=1024, max_decoded_bytes=decoded_limit, max_requests=5
    )
    profile.save()
    site.routes["/snapshot"] = [reply]
    failed = invoke(profile, caplog, exit_code=1)
    assert (failed["error_code"], failed["requests_used"]) == (expected, 2)
    assert failed["checkpoint_revision"] == 0
    assert site.requests == 1


@pytest.mark.parametrize(
    ("encoding", "compress"), [("gzip", gzip.compress), ("deflate", zlib.compress)]
)
def test_conditional_fetch_keeps_revision_and_archives_compressed_wire_bytes(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    encoding: str,
    compress: Callable[[bytes], bytes],
) -> None:
    access = profile.config["access"]
    access["conditional_requests"] = {"etag": True, "last_modified": True}
    profile.save()
    date = "Sun, 22 Nov 2026 12:00:00 GMT"
    wire = compress(site.body)
    site.routes["/snapshot"] = [
        Reply(
            body=wire,
            headers={**JSON, "Content-Encoding": encoding, "ETag": '"v1"', "Last-Modified": date},
        ),
        Reply(status=304),
    ]
    first = invoke(profile, caplog)
    confirm = invoke(profile, caplog)
    assert (first["status"], first["bytes_received"], first["claim_count"]) == (
        "success",
        len(wire),
        3,
    )
    assert (confirm["status"], confirm["checkpoint_revision"], confirm["bytes_received"]) == (
        "not_modified",
        1,
        0,
    )
    sent = site.hits[-1][1]
    assert (sent["if-none-match"], sent["if-modified-since"]) == ('"v1"', date)
    assert runner.Archive.configured().verify()["captures"] == 2
    recorded = list(runner.Archive.configured().iter_metadata())
    assert [capture.payload_size for capture in recorded] == [len(wire), 0]
    assert len(rows(engine, state_table(CHECKPOINTS))) == 1


def test_redirect_drops_credentials_and_redacts_storage_and_debug_logs(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token, query = token_urlsafe(24), token_urlsafe(24)
    monkeypatch.setenv("KN_TEST_SOURCE_TOKEN", token)
    access = profile.config["access"]
    access.update(
        auth_env="KN_TEST_SOURCE_TOKEN",
        allowed_hosts=["fixture.localhost", "mirror.localhost"],
        redirect_policy="allowlisted",
        secret_query_parameters=["cursor_cap"],
    )
    access["request_budget"]["max_requests"] = 4
    profile.save()
    target = f"/final?cursor_cap={query}"
    site.routes["/snapshot"] = [
        Reply(
            302,
            headers={"Location": f"https://mirror.localhost:{site.port}{target}", "X-Echo": token},
        )
    ]
    site.routes[target] = [Reply(body=site.body, headers={**JSON, "ETag": f'"{query}"'})]
    caplog.set_level(logging.DEBUG)
    assert invoke(profile, caplog)["status"] == "success"
    assert [headers.get("authorization") for _, headers in site.hits] == [
        None,
        f"Bearer {token}",
        None,
        None,
    ]
    archive = runner.Archive.configured()
    capture = next(archive.iter_metadata())
    assert capture.origin_uri == f"https://mirror.localhost:{site.port}/final"
    assert capture.http is not None
    assert "etag" not in dict(capture.http.response_headers)
    _assert_redacted(archive.root, caplog.text, token, query)


def test_echoed_credential_is_not_archived(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token = token_urlsafe(24)
    monkeypatch.setenv("KN_TEST_SOURCE_TOKEN", token)
    profile.config["access"]["auth_env"] = "KN_TEST_SOURCE_TOKEN"
    profile.save()
    caplog.set_level(logging.DEBUG)
    site.routes["/snapshot"] = [
        Reply(
            body=gzip.compress(token.encode("ascii")), headers={**JSON, "Content-Encoding": "gzip"}
        )
    ]
    result = invoke(profile, caplog, exit_code=1)
    assert (result["status"], result["error_code"]) == ("blocked", "payload_invalid")
    archive = runner.Archive.configured()
    assert not list(archive.iter_metadata())
    _assert_redacted(archive.root, caplog.text, token)


def _assert_redacted(root: Path, log: str, *secrets: str) -> None:
    payloads = [gzip.decompress(path.read_bytes()) for path in root.rglob("*.warc.gz")]
    for secret in secrets:
        assert secret not in log
        assert all(secret.encode("ascii") not in payload for payload in payloads)
