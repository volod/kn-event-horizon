"""Independent fixtures for location resolution, publication and Drive reads."""

import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from hashlib import sha256
from pathlib import Path
from ssl import SSLContext
from zipfile import ZipFile

import httpx
import pytest

from kn import cli
from kn.engine.http import network
from kn.engine.packages import drive
from kn.engine.packages.files import PackageError, PackageLimits
from kn.engine.packages.locations import resolve_location
from kn.engine.packages.staging import PackageStaging

LIMITS = PackageLimits(4096, 2048, 4)
DRIVE_ID = "fixture-file"
TOKEN = "fixture-access-marker"


class DriveStub:
    def __init__(self, archive: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.body = archive.read_bytes()
        self.metadata: dict[str, object] = {
            "name": "release.zip",
            "mimeType": "application/zip",
            "sha256Checksum": sha256(self.body).hexdigest(),
            "size": str(len(self.body)),
            "headRevisionId": "revision-1",
        }
        self.media_status = 200
        self.queries: list[dict[str, str]] = []
        monkeypatch.setattr(drive, "access_token", lambda path: TOKEN)

        async def address_for(host: str, port: int) -> str:
            assert (host, port) == ("www.googleapis.com", 443)
            return "8.8.8.8"

        monkeypatch.setattr(network, "address_for", address_for)
        monkeypatch.setattr(network, "exchange", self.exchange)

    @asynccontextmanager
    async def exchange(
        self,
        url: httpx.URL,
        address: str,
        headers: dict[str, str],
        *,
        trust: SSLContext,
        method: str,
        content: bytes | None,
    ) -> AsyncIterator[httpx.Response]:
        assert url.path == f"/drive/v3/files/{DRIVE_ID}"
        assert (method, content) == ("GET", None)
        assert headers["Authorization"] == f"Bearer {TOKEN}"
        assert trust.check_hostname
        query = dict(url.params)
        self.queries.append(query)
        if query.get("alt") == "media":
            yield httpx.Response(
                self.media_status,
                stream=httpx.ByteStream(self.body),
                headers={"location": "https://elsewhere.invalid/private"},
            )
        else:
            assert set(query["fields"].split(",")) == set(self.metadata)
            yield httpx.Response(200, stream=httpx.ByteStream(json.dumps(self.metadata).encode()))


def _zip(path: Path, entries: dict[str, bytes]) -> Path:
    with ZipFile(path, "w") as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return path


@pytest.fixture
def package(tmp_path: Path) -> tuple[Path, Path]:
    directory = tmp_path / "package"
    directory.mkdir()
    (directory / "a.json").write_bytes(b"{}")
    return directory, _zip(tmp_path / "release.zip", {"a.json": b"{}"})


@pytest.fixture
def staging(tmp_path: Path) -> PackageStaging:
    return PackageStaging(tmp_path / "archive", "example", "source", LIMITS)


def test_all_locations_stage_one_snapshot_and_unchanged_drive_needs_one_request(
    staging: PackageStaging, package: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    directory, archive = package
    stub = DriveStub(archive, monkeypatch)
    remote = resolve_location(f"gdrive:{DRIVE_ID}", directory, directory.parent)
    results = [staging.fetch(location) for location in (directory, archive, remote)]
    assert len({result.manifest.snapshot for result in results}) == 1
    assert len({result.path for result in results}) == 3
    assert (results[-1].path / "archive.zip").read_bytes() == archive.read_bytes()
    for location, result in zip((directory, archive, remote), results, strict=True):
        assert json.loads((result.path / "manifest.json").read_text())["snapshot"] == (
            result.manifest.snapshot
        )
        assert staging.latest_files(location) == {"a.json": b"{}"}
    assert len(stub.queries) == 2
    same = staging.fetch(remote)
    assert (same.status, same.path) == ("not_modified", results[-1].path)
    assert stub.queries == [stub.queries[0], stub.queries[1], stub.queries[0]]


def test_changed_zip_and_corrupt_stage_recover_without_losing_earlier_runs(
    staging: PackageStaging, package: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    directory, archive = package
    stub = DriveStub(archive, monkeypatch)
    location = resolve_location(f"gdrive:{DRIVE_ID}", directory, directory.parent)
    first = staging.fetch(location)
    (first.path / "package" / "a.json").write_bytes(b"tampered")
    with pytest.raises(PackageError, match="stage_snapshot"):
        staging.latest_files(location)
    recovered = staging.fetch(location)
    assert recovered.path != first.path
    assert recovered.manifest.snapshot == first.manifest.snapshot
    stub.body = _zip(archive, {"a.json": b'{"next":true}'}).read_bytes()
    stub.metadata.update(size=str(len(stub.body)), sha256Checksum="0" * 64)
    with pytest.raises(PackageError, match="drive_checksum"):
        staging.fetch(location)
    assert staging.latest_files(location) == {"a.json": b"{}"}
    stub.metadata.update(
        sha256Checksum=sha256(stub.body).hexdigest(),
        headRevisionId="revision-2",
    )
    changed = staging.fetch(location)
    assert changed.manifest.snapshot != first.manifest.snapshot
    assert staging.latest_files(location) == {"a.json": b'{"next":true}'}
    assert recovered.path.is_dir()


def test_republished_zip_of_identical_files_keeps_its_snapshot(
    staging: PackageStaging, package: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    directory, archive = package
    stub = DriveStub(archive, monkeypatch)
    location = resolve_location(f"gdrive:{DRIVE_ID}", directory, directory.parent)
    first = staging.fetch(location)
    with ZipFile(archive, "a") as zipped:
        zipped.comment = b"new publication"
    stub.body = archive.read_bytes()
    stub.metadata.update(size=str(len(stub.body)), sha256Checksum=sha256(stub.body).hexdigest())
    second = staging.fetch(location)
    assert second.status == "success"
    assert second.path != first.path
    assert second.manifest.snapshot == first.manifest.snapshot


@pytest.mark.parametrize(
    ("changes", "status", "reason", "requests"),
    [
        ({"mimeType": "application/vnd.google-apps.spreadsheet"}, 200, "drive_not_zip", 1),
        ({"mimeType": "application/vnd.google-apps.folder"}, 200, "drive_not_zip", 1),
        ({"sha256Checksum": "0" * 64}, 200, "drive_checksum", 2),
        ({"size": "99999"}, 200, "archive_size", 1),
        ({"size": "2"}, 200, "drive_size", 2),
        ({}, 302, "drive_http", 2),
    ],
)
def test_refused_drive_leaves_no_published_stage(
    staging: PackageStaging,
    package: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    changes: dict[str, str],
    status: int,
    reason: str,
    requests: int,
) -> None:
    directory, archive = package
    stub = DriveStub(archive, monkeypatch)
    stub.metadata.update(changes)
    stub.media_status = status
    location = resolve_location(f"gdrive:{DRIVE_ID}", directory, directory.parent)
    with pytest.raises(PackageError, match=reason):
        staging.fetch(location)
    assert len(stub.queries) == requests
    assert list(staging.directory.iterdir()) == []
    with pytest.raises(PackageError, match="stage_missing"):
        staging.latest_files(location)


def test_hostile_drive_zip_never_publishes(
    staging: PackageStaging, package: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    directory, archive = package
    _zip(archive, {"../escape": b"hostile"})
    DriveStub(archive, monkeypatch)
    location = resolve_location(f"gdrive:{DRIVE_ID}", directory, directory.parent)
    with pytest.raises(PackageError, match="unsafe_path"):
        staging.fetch(location)
    assert list(staging.directory.iterdir()) == []
    assert not (staging.directory / "escape").exists()


@pytest.mark.parametrize("value", ["https://drive.google.com/file/d/x", "gdrive:../x", "gdrive:"])
def test_location_rejects_links_and_malformed_ids(tmp_path: Path, value: str) -> None:
    with pytest.raises(PackageError, match="package_location"):
        resolve_location(value, tmp_path / "default", tmp_path)


def test_missing_key_path_and_token_are_absent_from_cli_logs(
    tmp_path: Path,
    package: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    key = tmp_path / "private-key-name.json"
    monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", str(tmp_path / "archive"))
    monkeypatch.setenv("KN_GDRIVE_CREDENTIALS_FILE", str(key))
    args = ["--json", "space", "satcom", "fetch", f"gdrive:{DRIVE_ID}"]
    assert cli.main(args) == 1
    assert json.loads(caplog.records[-1].message)["error"]["reason"] == "drive_credentials"
    stub = DriveStub(package[1], monkeypatch)
    stub.media_status = 403
    assert cli.main(args) == 1
    assert json.loads(caplog.records[-1].message)["error"]["reason"] == "drive_http"
    assert str(key) not in caplog.text
    assert TOKEN not in caplog.text
