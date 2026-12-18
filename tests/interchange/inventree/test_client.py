"""The test-stack client reaches only loopback HTTPS with a private token file."""

import json
import logging
from pathlib import Path
from typing import Any

import httpx
import pytest

from kn.interchange.inventree import client as client_module
from kn.interchange.inventree import seed_command
from kn.interchange.inventree.client import (
    PAGE_LIMIT,
    Client,
    ClientError,
    Endpoint,
    loopback_url,
    read_token,
)


@pytest.mark.parametrize(
    "url",
    [
        "https://localhost:28443/",
        "https://inventree-test.localhost:28443",
        "https://127.0.0.1:28443",
        "https://[::1]:38443",
    ],
)
def test_a_loopback_https_url_is_accepted(url: str) -> None:
    assert loopback_url(url) == url.rstrip("/")


@pytest.mark.parametrize(
    ("url", "message"),
    [
        ("http://localhost:28080", "https:// only"),
        ("https://inventree.lan:8443", "loopback"),
        ("https://192.168.1.20:8443", "loopback"),
        ("https://localhost.example.com", "loopback"),
    ],
)
def test_any_other_url_is_refused(url: str, message: str) -> None:
    with pytest.raises(ClientError, match=message):
        loopback_url(url)


def test_the_token_comes_from_a_private_file(tmp_path: Path) -> None:
    path = tmp_path / "token"
    path.write_text("inv-abc\nignored\n", encoding="utf-8")
    path.chmod(0o600)
    assert read_token(path) == "inv-abc"
    path.chmod(0o644)
    with pytest.raises(ClientError, match="mode 600"):
        read_token(path)
    path.write_text("", encoding="utf-8")
    path.chmod(0o600)
    with pytest.raises(ClientError, match="empty"):
        read_token(path)


def _client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, handler: Any) -> Client:
    """A client whose HTTP calls go to handler instead of the network."""
    token = tmp_path / "token"
    token.write_text("inv-abc\n", encoding="utf-8")
    token.chmod(0o600)
    real = httpx.Client

    def offline(**options: Any) -> httpx.Client:
        options.pop("verify")
        return real(transport=httpx.MockTransport(handler), **options)

    monkeypatch.setattr(client_module.httpx, "Client", offline)
    monkeypatch.setattr(client_module.ssl, "create_default_context", lambda cafile: None)
    return Client(Endpoint("https://localhost:28443", tmp_path / "ca.crt", token))


def test_lists_walk_every_page_with_the_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        offset = int(request.url.params["offset"])
        names = [{"pk": n} for n in range(offset, min(offset + PAGE_LIMIT, 150))]
        return httpx.Response(200, json={"count": 150, "results": names})

    with _client(tmp_path, monkeypatch, handler) as api:
        assert len(list(api.items("/api/part/", IPN="X"))) == 150
        assert api.count("/api/part/") == 150
    assert [r.url.params["offset"] for r in seen] == ["0", "100", "0"]
    assert {r.headers["Authorization"] for r in seen} == {"Token inv-abc"}
    assert seen[0].url.params["IPN"] == "X"


def test_create_returns_the_object_and_an_error_names_the_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/":
            return httpx.Response(200, json={"version": "1.7.6", "apiVersion": 570})
        if request.method == "POST" and request.url.path == "/api/company/":
            return httpx.Response(201, json={"pk": 7, **json.loads(request.content)})
        return httpx.Response(403, json={"detail": "You do not have permission"})

    with _client(tmp_path, monkeypatch, handler) as api:
        assert api.info()["apiVersion"] == 570
        assert api.create("/api/company/", {"name": "A"}) == {"pk": 7, "name": "A"}
        with pytest.raises(ClientError, match="POST /api/part/: HTTP 403"):
            api.create("/api/part/", {})


def test_an_unreachable_stack_is_a_client_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with (
        _client(tmp_path, monkeypatch, handler) as api,
        pytest.raises(ClientError, match="refused"),
    ):
        api.info()


def test_the_seed_command_refuses_a_remote_url_and_a_missing_catalogue(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    common = ["--ca-file", str(tmp_path / "ca"), "--token-file", str(tmp_path / "token")]
    catalogue = Path(__file__).resolve().parents[2] / "fixtures/inventree/seed/catalogue.json"
    remote = ["--url", "https://inventree.lan:8443", "--catalogue", str(catalogue), *common]
    assert seed_command.main(remote) == 1
    assert "only a test stack on this host's loopback" in caplog.text
    missing = [
        "--url",
        "https://localhost:28443",
        "--catalogue",
        str(tmp_path / "none.json"),
        *common,
    ]
    assert seed_command.main(missing) == 1


def test_the_seed_command_seeds_and_reports_the_counts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    from tests.interchange.inventree.test_seed import CATALOGUE, FakeApi

    fake = FakeApi()

    class Offline(FakeApi):
        def __init__(self, endpoint: Endpoint) -> None:
            self.endpoint = endpoint

        def __enter__(self) -> FakeApi:
            return fake

        def __exit__(self, *details: object) -> None:
            return None

    monkeypatch.setattr(
        fake, "info", lambda: {"version": "1.7.6", "apiVersion": 570}, raising=False
    )
    monkeypatch.setattr(seed_command, "Client", Offline)
    arguments = ["--url", "https://localhost:28443", "--catalogue", str(CATALOGUE)]
    arguments += ["--ca-file", "ca", "--token-file", "token"]
    caplog.set_level(logging.INFO)
    assert seed_command.main(arguments) == 0
    assert "InvenTree 1.7.6 (API 570)" in caplog.text
    assert "price_breaks         10 in the API, as expected" in caplog.text
    assert seed_command.main([*arguments, "--verify-only"]) == 0
