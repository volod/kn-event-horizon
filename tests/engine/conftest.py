"""A loopback HTTPS server and disposable database for the fixture source."""

import ssl
import subprocess
from collections.abc import Iterator
from contextlib import suppress
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from secrets import token_hex
from threading import Thread
from typing import Any

import pytest
import sqlalchemy as sa
import yaml
from psycopg import sql

import kn.domains.space
from kn.contracts.document import read_document
from kn.db.rebuild import rebuild
from kn.engine import runner
from kn.engine.http import network
from tests.integration.harness import ROOT, IntegrationDatabase
from tests.sources.lifecycle_support import PAYLOAD, stage_profile, stage_registry
from tests.sources.lifecycle_support import SOURCE as SOURCE

DOMAIN = ROOT / "domains/fixture"


@dataclass
class Reply:
    status: int = 200
    body: bytes = b""
    headers: dict[str, str] = field(default_factory=dict)


@dataclass
class Site:
    body: bytes
    port: int = 0
    requests: int = 0
    routes: dict[str, list[Reply]] = field(default_factory=dict)
    hits: list[tuple[str, dict[str, str]]] = field(default_factory=list)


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
            if "Content-Length" not in reply.headers:
                self.send_header("Content-Length", str(len(reply.body)))
            self.end_headers()
            with suppress(BrokenPipeError, ConnectionResetError, ssl.SSLEOFError):
                if reply.body:
                    self.wfile.write(reply.body)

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
    for name in ("pyproject.toml", "AGENTS.md"):
        (tmp_path / name).touch()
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
    integration_database: IntegrationDatabase,
    engine_registry: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[sa.Engine]:
    name = f"kn_engine_{token_hex(8)}"
    database = sa.create_engine(
        "postgresql+psycopg://",
        creator=lambda: integration_database.connect(dbname=name),
    )
    monkeypatch.setenv("KN_ENVIRONMENT", "development")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr(runner, "engine_from_env", lambda: database)
    with integration_database.connect(autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            build_database(database, tmp_path)
            yield database
        finally:
            database.dispose()
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))
