"""Verify staging and location resolution for local packages."""

import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from kn.engine.packages.files import PackageError, PackageLimits
from kn.engine.packages.locations import resolve_location
from kn.engine.packages.staging import PackageStaging

LIMITS = PackageLimits(4096, 2048, 4)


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


def test_local_directory_and_zip_stage_the_same_snapshot(
    staging: PackageStaging, package: tuple[Path, Path]
) -> None:
    directory, archive = package
    direct, zipped = [staging.fetch(location) for location in package]
    assert direct.manifest.snapshot == zipped.manifest.snapshot
    assert direct.path != zipped.path
    assert (zipped.path / "archive.zip").read_bytes() == archive.read_bytes()
    assert json.loads((zipped.path / "manifest.json").read_text())["snapshot"] == (
        zipped.manifest.snapshot
    )
    assert staging.latest_files(directory) == staging.latest_files(archive) == {"a.json": b"{}"}


def test_bad_refresh_preserves_stage_and_changed_zip_gets_new_snapshot(
    staging: PackageStaging, package: tuple[Path, Path]
) -> None:
    _, archive = package
    first = staging.fetch(archive)
    _zip(archive, {"../escape": b"hostile"})
    with pytest.raises(PackageError, match="unsafe_path"):
        staging.fetch(archive)
    assert staging.latest_files(archive) == {"a.json": b"{}"}

    (first.path / "package" / "a.json").write_bytes(b"tampered")
    with pytest.raises(PackageError, match="stage_snapshot"):
        staging.latest_files(archive)

    _zip(archive, {"a.json": b'{"next":true}'})
    changed = staging.fetch(archive)
    assert changed.manifest.snapshot != first.manifest.snapshot
    assert staging.latest_files(archive) == {"a.json": b'{"next":true}'}
    assert first.path.is_dir()


@pytest.mark.parametrize("value", ["https://drive.google.com/file/d/x", "gdrive:fixture-file"])
def test_location_rejects_remote_package_identifiers(tmp_path: Path, value: str) -> None:
    with pytest.raises(PackageError, match="package_location"):
        resolve_location(value, tmp_path / "default", tmp_path)
