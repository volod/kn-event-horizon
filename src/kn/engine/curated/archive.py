"""Retain exact observation files, their reviewed recipe and permitted page copies in WARC."""

import json
import re
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime, timedelta
from io import BytesIO
from typing import Any
from urllib.parse import urldefrag, urlsplit

from kn.archive import Archive
from kn.archive.files import check_directories
from kn.archive.model import (
    MAX_WARC_BODY,
    ArchiveError,
    BatchKey,
    Capture,
    Entry,
    Limits,
    Metadata,
    Retention,
    deletion_scope,
)
from kn.contracts.model import canonical
from kn.engine.adapter import Adapter
from kn.engine.archived import ArchivedPages
from kn.engine.batch import Page
from kn.engine.curated.profile import ATTACHMENT_FIELD, CuratedProfile, reviewed_host
from kn.engine.mapping.model import NativeRecord
from kn.engine.outcomes import ErrorCode, RunFailure
from kn.engine.packages.files import PackageError, PackageLimits, read_package_files
from kn.quality.project_root import discover_project_root
from kn.review.model import digest

CURATED_BATCH = "curated"
RECIPE_KEY = "recipe"
RECIPE_MIME = "application/vnd.kn.curation-profile.v1+json"
_OBSERVATIONS = "application/json"
_HTML = "text/html"
_ROW_PREFIX = "rows-"
_COPY_PREFIX = "page-"
_NAME = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,122}"
_OBSERVATION_FILE = re.compile(_NAME + r"\.json")
_PAGE_FILE = re.compile(_NAME + r"\.html")
_MAX_INPUT_FILES = 64
_LIMITS = Limits(MAX_WARC_BODY, MAX_WARC_BODY)
_FILE_LIMITS = PackageLimits(0, MAX_WARC_BODY, _MAX_INPUT_FILES)


def acquire(
    archive: Archive, key: BatchKey, profile: CuratedProfile, adapter: Adapter
) -> ArchivedPages:
    try:
        try:
            archive.batch(key)
        except ArchiveError as error:
            if error.code != "archive_file_missing":
                raise
            archive.commit(key, _captures(key, profile, adapter), limits=_LIMITS)
        return read_snapshot(archive, key, profile, code_digest=adapter.code_digest)
    except PackageError as error:
        code: ErrorCode = (
            "budget_exhausted"
            if error.code in {"too_many_files", "unpacked_size"}
            else "payload_invalid"
        )
        raise RunFailure(code) from None
    except (ArchiveError, OSError):
        raise RunFailure("integrity_lost") from None


def _captures(key: BatchKey, profile: CuratedProfile, adapter: Adapter) -> Iterator[Capture]:
    root = discover_project_root()
    directory = root / profile.directory
    check_directories(root, directory)
    if not directory.is_dir():
        raise RunFailure("payload_invalid")
    files = read_package_files(directory, _FILE_LIMITS)
    observations = [
        (name, data) for name, data in files.items() if "/" not in name and name.endswith(".json")
    ]
    if not observations or any(not _OBSERVATION_FILE.fullmatch(name) for name, _ in observations):
        raise RunFailure("payload_invalid")
    now = datetime.now(UTC)
    copies = _page_copies(profile, adapter, observations, files, now)
    if sum(len(data) for _, data in observations) + sum(map(len, copies.values())) > MAX_WARC_BODY:
        raise RunFailure("budget_exhausted")
    origin = f"urn:kn:curated:{key.source_id}"
    scope = deletion_scope(key.source_id)
    retention = Retention(
        access="internal",
        deletion_scope=scope,
        expires_at=now + timedelta(days=profile.retention_days),
    )

    def capture(name: str, uri: str, mime: str, data: bytes, timestamp: datetime) -> Capture:
        return Capture(
            key=name,
            origin_uri=uri,
            fetched_at=timestamp,
            body=BytesIO(data),
            config_sha256=profile.config_digest,
            code_sha256=adapter.code_digest,
            retention=retention,
            mime_type=mime,
        )

    yield capture(RECIPE_KEY, origin, RECIPE_MIME, canonical(profile.config).encode("ascii"), now)
    for index, (name, data) in enumerate(observations, 1):
        yield capture(f"{_ROW_PREFIX}{index:04d}", f"{origin}:{name}", _OBSERVATIONS, data, now)
    for index, ((uri, at), data) in enumerate(sorted(copies.items()), 1):
        yield capture(f"{_COPY_PREFIX}{index:04d}", uri, _HTML, data, at)


def _page_copies(
    profile: CuratedProfile,
    adapter: Adapter,
    observations: list[tuple[str, bytes]],
    files: dict[str, bytes],
    now: datetime,
) -> dict[tuple[str, datetime], bytes]:
    copies: dict[tuple[str, datetime], bytes] = {}
    for _, data in observations:
        for row in adapter.parse(data).records:
            attachment = _copy_for(profile, files, row, now)
            if attachment is None:
                continue
            identity, body = attachment
            if copies.setdefault(identity, body) != body:
                raise RunFailure("integrity_lost")
            if len(copies) > _MAX_INPUT_FILES:
                raise RunFailure("budget_exhausted")
    return copies


def _copy_for(
    profile: CuratedProfile, files: dict[str, bytes], row: NativeRecord, now: datetime
) -> tuple[tuple[str, datetime], bytes] | None:
    cited = profile.validate_row(row, now)
    name = row.fields.get(ATTACHMENT_FIELD)
    if isinstance(cited, tuple) or name is None:
        return None
    if reviewed_host(urlsplit(cited.origin_uri)) not in profile.capture_hosts:
        raise RunFailure("permission_denied", "blocked")
    if not isinstance(name, str) or not _PAGE_FILE.fullmatch(name):
        raise RunFailure("payload_invalid")
    body = files.get(f"pages/{name}")
    if not body:
        raise RunFailure("payload_invalid")
    return (urldefrag(cited.origin_uri).url, cited.captured_at), body


def read_recipe(archive: Archive, metadata: Metadata) -> dict[str, Any]:
    with BytesIO() as payload:
        archive.replay(metadata.record_id, payload)
        try:
            config = json.loads(payload.getvalue())
        except (ValueError, RecursionError):
            raise ArchiveError("curated_recipe") from None
    if not isinstance(config, dict) or digest(config) != metadata.config_sha256:
        raise ArchiveError("curated_recipe")
    return config


def read_snapshot(
    archive: Archive,
    key: BatchKey,
    profile: CuratedProfile,
    *,
    code_digest: str,
    restoring: bool = False,
) -> ArchivedPages:
    entries = archive.batch(key).captures
    manifest = {entry.key: entry for entry in entries}
    recipe = manifest.pop(RECIPE_KEY, None)
    if recipe is None or any(entry.backend != "warc" for entry in entries):
        raise ArchiveError("curated_manifest")
    expected = (profile.config_digest, code_digest)
    _check_capture(archive.replay(recipe.record_id, None), RECIPE_MIME, expected)
    observations, copies = _snapshot_entries(archive, manifest, restoring)
    annex = tuple(archive.replay(entry.record_id, None) for entry in copies)
    size = sum(item.payload_size for item in annex)
    for item in annex:
        _check_capture(item, _HTML, expected)
    pages = _read_observations(archive, profile, observations, expected, size)
    token = digest(
        (
            [(page.capture.origin_uri, page.capture.payload_sha256) for page in pages],
            [(item.origin_uri, item.fetched_at.isoformat(), item.payload_sha256) for item in annex],
        )
    )
    return ArchivedPages(pages, False, snapshot_token=token)


def _snapshot_entries(
    archive: Archive, manifest: dict[str, Entry], restoring: bool
) -> tuple[list[Entry], list[Entry]]:
    observations = sorted(
        (entry for entry in manifest.values() if entry.key.startswith(_ROW_PREFIX)),
        key=lambda entry: entry.key,
    )
    copies = sorted(
        (entry for entry in manifest.values() if entry.key.startswith(_COPY_PREFIX)),
        key=lambda entry: entry.key,
    )
    if (
        not 1 <= len(observations) <= _MAX_INPUT_FILES
        or len(copies) > _MAX_INPUT_FILES
        or len(observations) + len(copies) != len(manifest)
    ):
        raise ArchiveError("curated_manifest")
    if restoring:
        observations = [entry for entry in observations if not archive.is_tombstoned(entry)]
        copies = [entry for entry in copies if not archive.is_tombstoned(entry)]
        if not observations:
            raise ArchiveError("capture_tombstoned")
    return observations, copies


def _read_observations(
    archive: Archive,
    profile: CuratedProfile,
    observations: Sequence[Entry],
    expected: tuple[str, str],
    size: int,
) -> tuple[Page, ...]:
    pages: list[Page] = []
    for entry in observations:
        with BytesIO() as payload:
            metadata = archive.replay(entry.record_id, payload)
            _check_capture(metadata, _OBSERVATIONS, expected)
            size += metadata.payload_size
            if size > MAX_WARC_BODY:
                raise ArchiveError("curated_capture")
            pages.append(Page(metadata, payload.getvalue(), profile.cite))
    return tuple(pages)


def _check_capture(metadata: Metadata, mime: str, digests: tuple[str, str]) -> None:
    if (
        metadata.kind != "resource"
        or metadata.mime_type != mime
        or (metadata.config_sha256, metadata.code_sha256) != digests
    ):
        raise ArchiveError("curated_capture")
