"""A loopback HTTPS server and disposable database for the fixture source."""

import os
import socket
import ssl
import struct
import subprocess
from collections.abc import Iterator
from contextlib import suppress
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread
from typing import Any

import pytest
import sqlalchemy as sa
import yaml

import kn.domains.space
from kn.contracts.document import read_document
from kn.db.rebuild import rebuild
from kn.engine import runner
from kn.engine.http import network
from tests.integration.harness import ROOT
from tests.sources.lifecycle_support import PAYLOAD, stage_profile, stage_registry
from tests.sources.lifecycle_support import SOURCE as SOURCE

DOMAIN = ROOT / "domains/fixture"
RESET_ON_CLOSE = struct.pack("ii", 1, 0)
HANDOVER_SECONDS = 5


@dataclass
class Reply:
    status: int = 200
    body: bytes = b""
    headers: dict[str, str] = field(default_factory=dict)
    declared: bool = True
    # Reset the connection once the client has read this much of the body.
    reset_after: int | None = None


@dataclass
class Site:
    body: bytes
    port: int = 0
    requests: int = 0
    routes: dict[str, list[Reply]] = field(default_factory=dict)
    hits: list[tuple[str, dict[str, str]]] = field(default_factory=list)
    bytes_read: Event = field(default_factory=Event)
    was_reset: Event = field(default_factory=Event)

    def await_reset(self) -> None:
        """Called by the client after it read a chunk: go on only when the connection is reset."""
        self.bytes_read.set()
        assert self.was_reset.wait(HANDOVER_SECONDS)


@pytest.fixture
def site(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Site]:
    fixture = Site(PAYLOAD.read_bytes())
    key = tmp_path / "test-tls-key.pem"
    cert = tmp_path / "test-tls-cert.pem"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-noenc",
            "-keyout",
            str(key),
            "-out",
            str(cert),
            "-days",
            "1",
            "-subj",
            "/CN=fixture.localhost",
            "-addext",
            "subjectAltName=DNS:fixture.localhost,DNS:mirror.localhost",
        ],
        check=True,
        capture_output=True,
    )
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert, key)
    key.unlink()
    monkeypatch.setenv("SSL_CERT_FILE", str(cert))
    resolve = network.address_for

    async def fixture_address(host: str, port: int, retry: int = 0) -> str:
        if host in {"fixture.localhost", "mirror.localhost", "wrong-cert.localhost"}:
            assert port == fixture.port
            return "127.0.0.1"
        return await resolve(host, port, retry)

    monkeypatch.setattr(network, "address_for", fixture_address)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            fixture.hits.append(
                (self.path, {name.lower(): value for name, value in self.headers.items()})
            )
            if self.path != "/robots.txt":
                fixture.requests += 1
            route = fixture.routes.get(self.path)
            if route:
                reply = route.pop(0) if len(route) > 1 else route[0]
            elif self.path == "/robots.txt":
                reply = Reply(status=404)
            else:
                reply = Reply(body=fixture.body, headers={"Content-Type": "application/json"})
            self.send_response(reply.status)
            for name, value in reply.headers.items():
                self.send_header(name, value)
            if reply.declared and "Content-Length" not in reply.headers:
                self.send_header("Content-Length", str(len(reply.body)))
            self.end_headers()
            with suppress(BrokenPipeError, ConnectionResetError, ssl.SSLEOFError):
                if reply.body:
                    self.wfile.write(reply.body[: reply.reset_after])
                if reply.reset_after is not None:
                    self._reset()

        def _reset(self) -> None:
            assert fixture.bytes_read.wait(HANDOVER_SECONDS)
            self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, RESET_ON_CLOSE)
            os.close(self.connection.detach())
            fixture.was_reset.set()

        def log_message(self, format: str, *args: object) -> None:
            return

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.socket = tls.wrap_socket(server.socket, server_side=True)
        fixture.port = server.server_port
        thread = Thread(target=lambda: server.serve_forever(poll_interval=0.02), daemon=True)
        thread.start()
        try:
            yield fixture
        finally:
            server.shutdown()
            thread.join()


@dataclass
class ProfileFile:
    path: Path
    config: dict[str, Any]

    def save(self) -> None:
        self.path.write_text(yaml.safe_dump(self.config), encoding="ascii")


@pytest.fixture
def profile(site: Site, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ProfileFile:
    monkeypatch.setattr(kn.domains.space, "__path__", [*kn.domains.space.__path__, str(DOMAIN)])
    archive = tmp_path / "archive"
    monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", str(archive))
    monkeypatch.setenv("KN_RAW_INDEX_DIR", "")
    path = stage_profile(tmp_path)
    config = read_document(path)
    config["access"]["endpoints"] = [f"https://fixture.localhost:{site.port}/snapshot"]
    config["access"]["rate_limit"] = {"requests": 100, "per_seconds": 1}
    profile = ProfileFile(path, config)
    profile.save()
    return profile


def build_database(engine: sa.Engine, data_dir: Path) -> None:
    with engine.begin() as connection:
        rebuild(connection, data_dir=data_dir)


@pytest.fixture
def engine_registry(profile: ProfileFile, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return stage_registry(tmp_path, monkeypatch)


@pytest.fixture
def engine(
    committed_engine: sa.Engine,
    engine_registry: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> sa.Engine:
    monkeypatch.setenv("KN_ENVIRONMENT", "development")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr(runner, "engine_from_env", lambda role="reader": committed_engine)
    build_database(committed_engine, tmp_path)
    return committed_engine
