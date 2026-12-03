"""Publish complete package runs and an atomic latest pointer for each location."""

import re
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import ValidationError

from kn.archive.files import (
    check_directories,
    copy_payload,
    exclusive_lock,
    file_info,
    mkdirs,
    open_regular,
    publish,
    read_small,
    reclaim_staging,
    staging,
    sync_directory,
    sync_file,
    synced_write,
)
from kn.archive.model import ArchiveError, ByteCount, Digest, Document, VersionOne
from kn.contracts.model import canonical
from kn.engine.packages.drive import Drive, DriveMetadata
from kn.engine.packages.files import (
    ZIP_SUFFIX,
    PackageError,
    PackageLimits,
    read_package_files,
    snapshot_identity,
)
from kn.engine.packages.locations import DriveLocation, PackageLocation

_ARCHIVE = "archive.zip"
_MANIFEST = "manifest.json"
_PACKAGE = "package"
_RUN_ID = re.compile(rb"[a-f0-9]{32}\n")
_POINTER_LIMIT = 33
_SCOPE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")
_MANIFEST_LIMIT = 4096


class Manifest(Document):
    version: VersionOne = 1
    location: Digest
    snapshot: Digest
    files: ByteCount
    unpacked_bytes: ByteCount
    archive_sha256: Digest | None = None


@dataclass(frozen=True, slots=True)
class StagedPackage:
    status: Literal["success", "not_modified"]
    path: Path
    manifest: Manifest


class PackageStaging:
    def __init__(self, root: Path, domain: str, source_id: str, limits: PackageLimits) -> None:
        if not all(_SCOPE.fullmatch(part) for part in (domain, source_id)):
            raise PackageError("stage_scope")
        self.root = root
        self.scope = (domain, source_id)
        self.limits = limits
        self.directory = root.joinpath("staging", *self.scope)

    def fetch(self, location: PackageLocation, credentials: Path | None = None) -> StagedPackage:
        key = _location_key(location)
        lock = self.root.joinpath("locks", "package-staging", *self.scope)
        check_directories(self.root, lock.parent)
        with exclusive_lock(lock):
            reclaim_staging(self.root, *self.scope)
            with staging(self.root, *self.scope) as pending:
                checksum: str | None
                if isinstance(location, DriveLocation):
                    drive = Drive(location, credentials)
                    metadata = drive.metadata(self.limits.max_archive_bytes)
                    if cached := self._cached(key, metadata):
                        return cached
                    drive.download(pending / _ARCHIVE, metadata)
                    files = self._read_files(pending / _ARCHIVE)
                    checksum = metadata.checksum
                else:
                    files, checksum = self._local(location, pending)
                return self._publish(pending, key, files, checksum)

    def latest_files(self, location: PackageLocation) -> dict[str, bytes]:
        path, manifest = self._latest(_location_key(location))
        return self._verified_files(path, manifest)

    def _cached(self, key: str, metadata: DriveMetadata) -> StagedPackage | None:
        try:
            path, manifest = self._latest(key)
            if manifest.archive_sha256 != metadata.checksum:
                return None
            info = file_info(path / _ARCHIVE, metadata.size)
            if (info.sha256, info.size) != (metadata.checksum, metadata.size):
                return None
            self._verified_files(path, manifest)
        except (ArchiveError, PackageError, OSError):
            return None
        return StagedPackage("not_modified", path, manifest)

    def _latest(self, key: str) -> tuple[Path, Manifest]:
        latest = self.directory / "latest"
        check_directories(self.root, latest)
        try:
            pointer = read_small(latest / key, _POINTER_LIMIT)
        except ArchiveError as error:
            if error.code == "archive_file_missing":
                raise PackageError("stage_missing") from None
            raise PackageError("stage_manifest") from None
        if not _RUN_ID.fullmatch(pointer):
            raise PackageError("stage_manifest")
        path = self.directory / pointer.strip().decode("ascii")
        check_directories(self.root, path)
        try:
            manifest = Manifest.model_validate_json(read_small(path / _MANIFEST, _MANIFEST_LIMIT))
        except (ArchiveError, ValidationError, OSError):
            raise PackageError("stage_manifest") from None
        if manifest.location != key:
            raise PackageError("stage_manifest")
        return path, manifest

    def _verified_files(self, path: Path, manifest: Manifest) -> dict[str, bytes]:
        files = self._read_files(path / _PACKAGE)
        if (
            manifest.snapshot != snapshot_identity(files)
            or manifest.files != len(files)
            or manifest.unpacked_bytes != sum(map(len, files.values()))
        ):
            raise PackageError("stage_snapshot")
        return files

    def _read_files(self, path: Path) -> dict[str, bytes]:
        try:
            return read_package_files(path, self.limits)
        except PackageError as error:
            # A staged member name is supplied by the package, not by the operator.
            raise PackageError(error.code) from None

    def _local(self, path: Path, pending: Path) -> tuple[dict[str, bytes], str | None]:
        if path.is_symlink() or not path.is_file() or path.suffix.lower() != ZIP_SUFFIX:
            return self._read_files(path), None
        archive = pending / _ARCHIVE
        try:
            with open_regular(path) as source, archive.open("xb") as destination:
                result = copy_payload(source, destination, limit=self.limits.max_archive_bytes)
                sync_file(destination)
        except ArchiveError as error:
            code = "archive_size" if error.code == "payload_size" else "package_location"
            raise PackageError(code) from None
        return self._read_files(archive), result.sha256

    def _publish(
        self, pending: Path, key: str, files: dict[str, bytes], checksum: str | None
    ) -> StagedPackage:
        package = pending / _PACKAGE
        mkdirs(package)
        for name, data in files.items():
            member = package / name
            mkdirs(member.parent)
            synced_write(member, data)
            sync_directory(member.parent)
        manifest = Manifest(
            location=key,
            snapshot=snapshot_identity(files),
            files=len(files),
            unpacked_bytes=sum(map(len, files.values())),
            archive_sha256=checksum,
        )
        synced_write(pending / _MANIFEST, (canonical(manifest.model_dump()) + "\n").encode("ascii"))
        sync_directory(pending)
        path = self.directory / uuid4().hex
        publish(pending, path, self.root)
        with staging(self.root, *self.scope) as pointer:
            source = pointer / "latest"
            synced_write(source, (path.name + "\n").encode("ascii"))
            publish(source, self.directory / "latest" / key, self.root)
        return StagedPackage("success", path, manifest)


def _location_key(location: PackageLocation) -> str:
    value = str(location) if isinstance(location, Path) else f"gdrive:{location.file_id}"
    return sha256(value.encode("utf-8", errors="surrogateescape")).hexdigest()
