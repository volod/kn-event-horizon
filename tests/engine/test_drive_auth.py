"""Drive service-account authentication stays on the fixed OAuth endpoint."""

import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from ssl import SSLContext

import httpx
import pytest

from kn.engine.http import network
from kn.engine.packages import drive
from kn.engine.packages.files import PackageError

TOKEN = "fixture-access-marker"


def test_oauth_signs_for_the_read_only_scope_and_fixed_host(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    from urllib.parse import parse_qs

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from google.auth import jwt

    signer = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    key = tmp_path / "temporary-signer.json"
    key.write_text(
        json.dumps(
            {
                "type": "service_account",
                "client_email": "fixture@example.invalid",
                "private_key": signer.private_bytes(
                    serialization.Encoding.PEM,
                    serialization.PrivateFormat.PKCS8,
                    serialization.NoEncryption(),
                ).decode("ascii"),
                "token_uri": drive.TOKEN_URL,
            }
        )
    )
    exchanges: list[str] = []

    async def address_for(host: str, port: int) -> str:
        assert (host, port) == ("oauth2.googleapis.com", 443)
        return "8.8.8.8"

    @asynccontextmanager
    async def exchange(
        url: httpx.URL,
        address: str,
        headers: dict[str, str],
        *,
        trust: SSLContext,
        method: str,
        content: bytes | None,
    ) -> AsyncIterator[httpx.Response]:
        exchanges.append(str(url))
        assert str(url) == drive.TOKEN_URL
        assert method == "POST" and content is not None and trust.check_hostname
        assert "Authorization" not in headers
        assertion = parse_qs(content.decode("ascii"))["assertion"][0]
        public_key = signer.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        claims = jwt.decode(assertion, certs=public_key, audience=drive.TOKEN_URL)
        assert claims["iss"] == "fixture@example.invalid"
        assert claims["scope"] == drive.READ_ONLY
        response = json.dumps({"access_token": TOKEN, "expires_in": 3600}).encode("ascii")
        yield httpx.Response(200, stream=httpx.ByteStream(response))

    monkeypatch.setattr(network, "address_for", address_for)
    monkeypatch.setattr(network, "exchange", exchange)
    caplog.set_level(logging.DEBUG)
    assert drive.access_token(key) == TOKEN
    assert TOKEN not in caplog.text
    payload = json.loads(key.read_text())
    key.write_text(json.dumps({**payload, "token_uri": "https://elsewhere.invalid/token"}))
    with pytest.raises(PackageError, match="drive_credentials"):
        drive.access_token(key)
    assert exchanges == [drive.TOKEN_URL]
