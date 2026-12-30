"""A durable package ZIP preserves each member and covers replay options with the blob hash."""

from datetime import UTC, datetime, timedelta
from tempfile import TemporaryFile
from typing import Annotated
from zipfile import ZIP_MAX_COMMENT, BadZipFile, ZipFile, ZipInfo

from pydantic import BaseModel, ConfigDict, Field, JsonValue, ValidationError

from kn.archive import Archive
from kn.archive.model import (
    ArchiveError,
    BatchKey,
    Capture,
    Limits,
    Metadata,
    Retention,
    VersionOne,
    deletion_scope,
)
from kn.contracts.model import canonical
from kn.engine.packages.adapter import PackageProjection
from kn.engine.packages.files import PackageError, PackageLimits, snapshot_identity, zip_members
from kn.engine.packages.layout import PackageLayout
from kn.keys.registry import Digest

PACKAGE_MIME = "application/vnd.kn.prefetched-package+zip"
_CAPTURE_KEY = "package"
PACKAGE_BATCH = "snapshot"


class Recipe(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    version: VersionOne = 1
    entry_point: str
    options: dict[str, JsonValue]
    layout: PackageLayout | None = None
    snapshot: Digest
    unpacked_bytes: Annotated[int, Field(ge=0)]
    files: Annotated[int, Field(ge=1)]


def package_key(snapshot: str) -> str:
    """The capture key names the content, so the archive knows it after its bytes are purged."""
    return f"{_CAPTURE_KEY}-{snapshot}"


def commit_package(
    archive: Archive,
    key: BatchKey,
    recipe: Recipe,
    files: dict[str, bytes],
    projection: PackageProjection,
    config_digest: str,
    code_digest: str,
    retention_days: int,
) -> Metadata:
    comment = canonical(recipe.model_dump(mode="json")).encode("ascii")
    if len(comment) > ZIP_MAX_COMMENT:
        raise PackageError("replay_options_size")
    with TemporaryFile() as payload:
        with ZipFile(payload, "w") as zip_file:
            for name, data in sorted(files.items()):
                zip_file.writestr(ZipInfo(name), data)
            zip_file.comment = comment
        size = payload.tell()
        payload.seek(0)
        now = datetime.now(UTC)
        capture = Capture(
            key=package_key(recipe.snapshot),
            origin_uri=projection.origin_uri,
            fetched_at=now,
            body=payload,
            config_sha256=config_digest,
            code_sha256=code_digest,
            retention=Retention(
                access=projection.access,
                deletion_scope=deletion_scope(key.source_id),
                expires_at=now + timedelta(days=retention_days),
            ),
            backend="blob",
            mime_type=PACKAGE_MIME,
        )
        manifest = archive.commit(key, (capture,), limits=Limits(size, size))
    return archive.metadata(manifest.captures[0].record_id)


def package_record_id(archive: Archive, key: BatchKey) -> str:
    manifest = archive.batch(key)
    if len(manifest.captures) != 1:
        raise ArchiveError("package_batch")
    entry = manifest.captures[0]
    if entry.backend != "blob" or not entry.key.startswith(f"{_CAPTURE_KEY}-"):
        raise ArchiveError("package_batch")
    return entry.record_id


def read_package(archive: Archive, record_id: str) -> tuple[Metadata, Recipe, dict[str, bytes]]:
    try:
        with TemporaryFile() as payload:
            capture = archive.replay(record_id, payload)
            if capture.mime_type != PACKAGE_MIME or capture.kind != "blob":
                raise ArchiveError("package_capture")
            payload.seek(0)
            with ZipFile(payload) as zip_file:
                recipe = Recipe.model_validate_json(zip_file.comment)
                files = zip_members(
                    zip_file,
                    PackageLimits(capture.payload_size, recipe.unpacked_bytes, recipe.files),
                )
        if snapshot_identity(files) != recipe.snapshot:
            raise ArchiveError("package_snapshot")
    except (BadZipFile, ValidationError, PackageError, RuntimeError):
        raise ArchiveError("package_bundle") from None
    return capture, recipe, files
