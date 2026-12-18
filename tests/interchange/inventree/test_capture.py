"""Probe and capture against a scripted instance: archive, snapshots, and declared errors."""

import io
import json
import logging
import ssl
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from kn.archive import Archive
from kn.cli import main
from kn.contracts.diagnostics import ContractError
from kn.interchange.inventree import command, instance, session
from kn.interchange.inventree.capture import Captured, capture
from kn.interchange.inventree.instance import Instance
from kn.interchange.inventree.openapi import normalize
from kn.interchange.inventree.session import HEADERS, SCHEMA_PATH, InstanceError, probe
from kn.interchange.inventree.snapshots import (
    load_stored,
    read_sealed,
    sealed,
    snapshot_path,
    write_snapshot,
)
from tests.interchange.inventree.openapi_builder import Json, document

TOKEN = "inv-abc"
ROOT = {"server": "InvenTree", "version": "1.7.6", "apiVersion": 570}
PROFILE = """
profile_id: api-570
api_version: "570"
schema_digest: {digest}
operations:
  - {{resource: company, operation: list, fields: [name], filters: [tag_name]}}
"""

Handler = Callable[[httpx.Request], httpx.Response]


class Server:
    """An InvenTree whose answers a test can change."""

    def __init__(self) -> None:
        self.root: Json = dict(ROOT)
        self.openapi = document()
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        body = self.openapi if request.url.path == SCHEMA_PATH else self.root
        # A streamed body, as the network gives it.
        return httpx.Response(
            200,
            headers={"Content-Type": "application/json"},
            content=iter([json.dumps(body).encode("ascii")]),
        )


def _serve(monkeypatch: pytest.MonkeyPatch, handler: Handler) -> None:
    monkeypatch.setattr(
        session.httpx, "HTTPTransport", lambda **_options: httpx.MockTransport(handler)
    )
    monkeypatch.setattr(session.ssl, "create_default_context", lambda cafile: None)


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Server:
    result = Server()
    _serve(monkeypatch, result)
    return result


@pytest.fixture
def stack(tmp_path: Path) -> Instance:
    token = tmp_path / "token"
    token.write_text(TOKEN + "\n", encoding="utf-8")
    token.chmod(0o600)
    return Instance(
        instance_id="example",
        source_id="microelectronics:example",
        url="https://inventree.example.com:8443",
        ca_file=tmp_path / "ca.crt",
        token_file=token,
        timeout_seconds=5,
        max_response_bytes=10_000_000,
        retention_days=30,
        config_sha256="0" * 64,
    )


def _capture(tmp_path: Path, stack: Instance) -> Captured:
    return capture(tmp_path, tmp_path / "data", Archive(tmp_path / "archive"), stack, "570")


def _review(tmp_path: Path, digest: str) -> None:
    path = tmp_path / "interchange" / "inventree" / "profiles" / "api-570.yaml"
    path.parent.mkdir(parents=True)
    path.write_text(PROFILE.format(digest=digest), encoding="ascii")


def test_two_captures_give_one_snapshot_and_archive_both_responses(
    tmp_path: Path, server: Server, stack: Instance
) -> None:
    first, second = _capture(tmp_path, stack), _capture(tmp_path, stack)
    assert (first.status, second.status) == ("captured", "unchanged")
    assert first.snapshot.digest == second.snapshot.digest
    assert first.path == second.path == tmp_path / snapshot_path("570")
    assert load_stored(tmp_path, "570") == first.snapshot
    archive = Archive(tmp_path / "archive")
    assert archive.verify() == {
        "batches": 2,
        "captures": 4,
        "tombstones": 0,
        "status": "verified",
    }
    captures = {item.key: item for item in archive.iter_metadata()}
    assert captures.keys() == {"root", "openapi"}
    assert captures["openapi"].origin_uri == stack.url + SCHEMA_PATH
    # The archived bytes alone reproduce the snapshot.
    body = io.BytesIO()
    archive.replay(captures["openapi"].record_id, body)
    assert sealed(normalize(json.loads(body.getvalue()))) == first.snapshot


def test_the_token_goes_only_to_the_schema_of_an_inventree_host(
    tmp_path: Path, server: Server, stack: Instance
) -> None:
    _capture(tmp_path, stack)
    assert [(r.url.path, r.headers.get("Authorization")) for r in server.requests] == [
        ("/api/", None),
        (SCHEMA_PATH, f"Token {TOKEN}"),
    ]
    assert {r.headers["Accept-Language"] for r in server.requests} == {"en"}
    archived = b"".join(
        path.read_bytes() for path in (tmp_path / "archive").rglob("*") if path.is_file()
    )
    assert TOKEN.encode() not in archived
    for item in Archive(tmp_path / "archive").iter_metadata():
        assert item.http is not None
        assert "authorization" not in {name.lower() for name, _ in item.http.request_headers}
    server.requests.clear()
    server.root = {"server": "Other"}
    with pytest.raises(InstanceError):
        probe(stack)
    assert len(server.requests) == 1, "another host never receives the token"


def test_a_drifted_capture_keeps_the_reviewed_snapshot(
    tmp_path: Path, server: Server, stack: Instance
) -> None:
    reviewed = _capture(tmp_path, stack)
    _review(tmp_path, reviewed.snapshot.digest)
    company = server.openapi["components"]["schemas"]["Company"]
    company["properties"]["lei"] = {"type": "string"}
    added = _capture(tmp_path, stack)
    assert added.status == "compatible"
    del company["properties"]["name"]
    removed = _capture(tmp_path, stack)
    assert removed.status == "schema_drift"
    assert removed.comparison is not None and removed.comparison.report is not None
    assert [c.change for c in removed.comparison.report.changes] == ["field_removed"]
    assert removed.path.is_relative_to(tmp_path / "data" / "inventree-schema" / removed.run_id)
    assert read_sealed(removed.path) == removed.snapshot
    assert load_stored(tmp_path, "570") == reviewed.snapshot


def test_a_difference_without_a_review_is_drift(
    tmp_path: Path, server: Server, stack: Instance
) -> None:
    _capture(tmp_path, stack)
    server.openapi["components"]["schemas"]["Company"]["properties"]["lei"] = {"type": "string"}
    assert _capture(tmp_path, stack).status == "schema_drift"


def test_a_new_api_version_is_compared_with_the_target_and_not_taken_as_reviewed(
    tmp_path: Path, server: Server, stack: Instance
) -> None:
    _review(tmp_path, _capture(tmp_path, stack).snapshot.digest)
    server.root["apiVersion"], server.openapi = 579, document("579")
    for status in ("captured", "unchanged"):
        assert _capture(tmp_path, stack).status == status
    comparison = command.compare(tmp_path, sealed(normalize(server.openapi)), "570")
    assert comparison is not None and comparison.report is not None
    assert (comparison.status, comparison.profile) == ("compatible", None)
    assert comparison.report.from_version == "570"


def test_an_edited_snapshot_is_refused(tmp_path: Path, server: Server, stack: Instance) -> None:
    path = _capture(tmp_path, stack).path
    path.write_text(path.read_text().replace('"tag_name"', '"tags"'), encoding="ascii")
    with pytest.raises(ContractError, match="digest"):
        load_stored(tmp_path, "570")


def _status(code: int) -> Handler:
    return lambda _request: httpx.Response(code, content=b"{}")


def _refused(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("refused", request=request)


def _untrusted(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("tls", request=request) from ssl.SSLCertVerificationError("bad")


def _body(content: bytes, **headers: str) -> Handler:
    return lambda _request: httpx.Response(200, headers=headers, content=iter([content]))


@pytest.mark.parametrize(
    ("handler", "code"),
    [
        (_refused, "transient_network"),
        (_untrusted, "permission_denied"),
        (_status(301), "payload_invalid"),
        (_status(401), "auth_failed"),
        (_status(403), "permission_denied"),
        (_status(404), "payload_invalid"),
        (_status(429), "rate_limited"),
        (_status(503), "transient_network"),
        (_body(b"<html></html>"), "payload_invalid"),
        (_body(b"[]"), "payload_invalid"),
        (_body(b'{"server": "Other", "version": "1", "apiVersion": 570}'), "payload_invalid"),
        (_body(b'{"server": "InvenTree", "version": "1.7.6"}'), "payload_invalid"),
        (_body(b"{}", **{"Content-Encoding": "gzip"}), "payload_invalid"),
        (_body(b" " * 10_000_001), "budget_exhausted"),
    ],
)
def test_every_bad_host_has_a_declared_error_code(
    handler: Handler, code: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, stack: Instance
) -> None:
    _serve(monkeypatch, handler)
    with pytest.raises(InstanceError) as raised:
        _capture(tmp_path, stack)
    assert raised.value.code == code
    assert TOKEN not in raised.value.hint
    assert not (tmp_path / "archive").exists()
    assert not (tmp_path / "interchange").exists()


def test_a_schema_that_does_not_fit_the_root_is_refused(
    tmp_path: Path, server: Server, stack: Instance
) -> None:
    server.root["apiVersion"] = 571
    with pytest.raises(InstanceError) as raised:
        _capture(tmp_path, stack)
    assert raised.value.code == "payload_invalid"
    server.root, server.openapi = dict(ROOT), {"detail": TOKEN}
    with pytest.raises(InstanceError, match="payload_invalid"):
        probe(stack)
    stack.token_file.unlink()
    with pytest.raises(InstanceError, match="auth_failed"):
        probe(stack)


@pytest.fixture
def operator(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stack: Instance, server: Server
) -> Path:
    """A project root whose profile describes the scripted instance."""
    checkout = Path(__file__).resolve().parents[3]
    template = (checkout / "docs/guide/templates/inventree-instance.yaml").read_text()
    profile = tmp_path / "interchange/inventree/instances/example-inventree.yaml"
    profile.parent.mkdir(parents=True)
    profile.write_text(template, encoding="utf-8")
    (tmp_path / "deploy").mkdir()
    manifest = (checkout / "deploy/versions.yaml").read_text()
    (tmp_path / "deploy/versions.yaml").write_text(manifest)
    for name in ("URL", "CA_SHA256", "CA_FILE"):
        monkeypatch.delenv(f"KN_INVENTREE_{name}", raising=False)
    monkeypatch.setenv("KN_INVENTREE_TOKEN_FILE", str(stack.token_file))
    monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", str(tmp_path / "archive"))
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(command, "discover_project_root", lambda: tmp_path)
    monkeypatch.setattr(instance, "ca_sha256", lambda _path: "0" * 64)
    ca_file = tmp_path / "data" / instance.SECRETS / "root-ca.crt"
    ca_file.parent.mkdir(parents=True)
    ca_file.touch()
    return tmp_path


def _run(caplog: pytest.LogCaptureFixture, *arguments: str) -> tuple[int, Any]:
    caplog.set_level(logging.INFO, logger="kn.operator")
    status = main(["--json", "inventree", *arguments])
    return status, json.loads(caplog.records[-1].message)


EXAMPLE = ("--instance", "example-inventree")


def test_the_commands_report_review_and_drift(
    operator: Path, server: Server, caplog: pytest.LogCaptureFixture
) -> None:
    status, found = _run(caplog, "probe", *EXAMPLE)
    assert (status, found["status"], found["profile"]) == (0, "unreviewed", None)
    assert not (operator / "archive").exists(), "a probe stores nothing"

    status, taken = _run(caplog, "schema", "capture", *EXAMPLE)
    assert (status, taken["status"]) == (0, "captured")
    assert taken["path"] == "interchange/inventree/schemas/570/snapshot.json"
    _review(operator, taken["digest"])
    status, found = _run(caplog, "probe", *EXAMPLE)
    assert (status, found["status"], found["profile"]) == (0, "matched", "api-570")
    assert (found["version"], found["api_version"]) == ("1.7.6", "570")
    assert found["digest"] == taken["digest"]

    del server.openapi["components"]["schemas"]["Company"]["properties"]["name"]
    status, found = _run(caplog, "probe", *EXAMPLE)
    assert (status, found["status"], found["profile"]) == (1, "schema_drift", None)
    removed = {
        "change": "field_removed",
        "classification": "breaking",
        "key": "company.list.name",
    }
    assert found["changes"] == [removed]
    status, taken = _run(caplog, "schema", "capture", *EXAMPLE)
    assert (status, taken["status"]) == (1, "schema_drift")
    drifted = operator / taken["path"]
    status, report = _run(caplog, "schema", "diff", "570", str(drifted))
    assert (status, report["classification"]) == (0, "breaking")
    assert report["changes"] == [removed]

    assert main(["inventree", "probe", *EXAMPLE]) == 1
    lines = caplog.records[-1].message.splitlines()
    assert "schema_drift" in lines[0] and "Profile none" in lines[0]
    assert lines[1:] == ["breaking: company.list.name: field_removed"]


def test_the_commands_name_a_declared_error(
    operator: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    status, report = _run(caplog, "probe", "--instance", "absent")
    assert (status, report["error"]["reason"]) == (1, "configuration")
    monkeypatch.setenv("KN_INVENTREE_URL", "http://inventree.example.com:8080")
    status, report = _run(caplog, "probe", *EXAMPLE)
    assert (status, report["error"]["reason"]) == (1, "configuration")
    monkeypatch.delenv("KN_INVENTREE_URL")
    monkeypatch.setenv("KN_INVENTREE_CA_SHA256", "AA:BB")
    status, report = _run(caplog, "probe", *EXAMPLE)
    assert (status, report["error"]["reason"]) == (1, "configuration")
    monkeypatch.delenv("KN_INVENTREE_CA_SHA256")
    _serve(monkeypatch, _refused)
    status, report = _run(caplog, "probe", *EXAMPLE)
    assert (status, report["error"]["code"]) == (1, "E_INVENTREE")
    assert report["error"]["reason"] == "transient_network"
    status, report = _run(caplog, "schema", "diff", "570", "571")
    assert (status, report["error"]["code"]) == (1, "E_CONTRACT")


def test_a_diff_needs_the_profile_of_the_earlier_snapshot(
    operator: Path, server: Server, caplog: pytest.LogCaptureFixture
) -> None:
    snapshot = sealed(normalize(document()))
    write_snapshot(operator / snapshot_path("570"), snapshot)
    status, report = _run(caplog, "schema", "diff", "570", "570")
    assert (status, report["error"]["rule"]) == (1, "profile")
    _review(operator, snapshot.digest)
    path = operator / "interchange/inventree/profiles/api-570.yaml"
    status, report = _run(caplog, "schema", "diff", "570", "570", "--profile", str(path))
    assert (status, report["classification"], report["changes"]) == (0, "compatible", [])
    renamed = path.rename(path.with_name("other.yaml"))
    status, report = _run(caplog, "schema", "diff", "570", "570", "--profile", str(renamed))
    assert (status, report["error"]["rule"]) == (1, "profile")


def test_the_request_headers_hold_no_secret() -> None:
    assert "Authorization" not in HEADERS


def test_the_ca_fingerprint_is_that_of_the_first_certificate(tmp_path: Path) -> None:
    path = tmp_path / "ca.crt"
    marks = "-----BEGIN CERTIFICATE-----\n{}\n-----END CERTIFICATE-----\n"
    path.write_text("comment\n" + marks.format("AAAA") + marks.format("AAAB"))
    expected = "709e80c88487a2411e1ee4dfb9f22a861492d20c4765150c0c794abd70f8147c"
    assert instance.ca_sha256(path) == expected
    path.write_text("not a certificate")
    with pytest.raises(instance.AccessError, match="no readable CA certificate"):
        instance.ca_sha256(path)
