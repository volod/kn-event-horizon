"""Acquire, apply, and replay local package snapshots through shared ingestion state."""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import JsonValue
from sqlalchemy.engine import Connection, RowMapping
from sqlalchemy.exc import DataError, IntegrityError

from kn.archive import Archive
from kn.archive.model import ArchiveError, BatchKey, Metadata, deletion_scope
from kn.archive.purges import is_purged
from kn.archive.rules import read_rules
from kn.engine.attempts import Attempt, finish, register, source_lock
from kn.engine.checkpoints import INITIAL_REVISION, Advance, advance_checkpoint, latest_checkpoint
from kn.engine.outcomes import ErrorCode, Metrics, RunFailure
from kn.engine.packages.adapter import (
    PackageAdapter,
    PackageProjection,
    package_code_digest,
    resolve_adapter,
)
from kn.engine.packages.bundle import (
    PACKAGE_BATCH,
    Recipe,
    commit_package,
    package_key,
    package_record_id,
    read_package,
)
from kn.engine.packages.files import PackageError, snapshot_identity
from kn.engine.packages.loaded import loaded_runs, name_loaded, refused_commit
from kn.engine.packages.profile import PackageProfile, PackageStream
from kn.engine.packages.reports import publish_report
from kn.engine.packages.storage import snapshot_record
from kn.engine.retained import check_retained_source, purged_report, require_retained_source
from kn.engine.snapshot_state import (
    batch_applied,
    batch_key,
    checkpoint_batch,
    loaded_batches,
    note_unchanged,
    register_batch,
    replays_older,
)
from kn.identity.store import lock as identity_lock
from kn.review.deleted_rows import reapply
from kn.sources.catalogue import require_source_decision
from kn.sources.config.schema import CrawlerConfigError

_LOG = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ArchivedPackage:
    capture: Metadata
    snapshot: str
    projection: PackageProjection


def package_operation(
    connection: Connection, config: dict[str, Any], data_dir: Path, archive_run_id: str | None
) -> dict[str, object]:
    profile = PackageProfile.from_config(config)
    stream = profile.registration.stream
    source_id = stream.source_id
    domain = source_id.partition(":")[0]
    with source_lock(connection, stream):
        with connection.begin():
            approval = config["approval"]
            require_source_decision(
                connection, source_id, approval["approver"], approval["reference"], state="enabled"
            )
            adapter = resolve_adapter(profile.entry_point, domain)
            options = adapter.configure(config)
            code = package_code_digest(profile.entry_point, adapter)
            archive = Archive.configured()
            require_retained_source(archive, source_id)
            attempt = register(connection, profile.registration, code, archive_run_id)
            checkpoint = latest_checkpoint(connection, stream)
        key = BatchKey(
            domain=domain,
            source_id=source_id,
            run_id=archive_run_id or attempt.run_id,
            batch_id=PACKAGE_BATCH,
        )
        try:
            if archive_run_id is not None:
                package = _read_archived(archive, package_record_id(archive, key), key=key)
            elif (record_id := _committed_record(archive, key)) is not None:
                package = _read_archived(archive, record_id, key=key)
            else:
                files = profile.files(data_dir, archive.root)
                snapshot = snapshot_identity(files)
                with connection.begin():
                    known = _unchanged(
                        connection, archive, attempt, checkpoint, snapshot, profile, code
                    )
                    if known or _stays_out(archive, source_id, snapshot):
                        return _without_load(
                            connection, data_dir, archive, attempt, checkpoint, known=known
                        )
                    # A history without this package keeps a rebuild from loading it if its load fails.
                    _name_loads(connection, archive, source_id)
                package = _commit(archive, key, profile, adapter, options, code, files, snapshot)
        except RunFailure as error:
            return _failed(connection, attempt, checkpoint, error)
        except (PackageError, ArchiveError, OSError) as error:
            failure: ErrorCode = (
                "payload_invalid" if isinstance(error, PackageError) else "integrity_lost"
            )
            _failed(connection, attempt, checkpoint, RunFailure(failure))
            raise
        try:
            with refused_commit(archive.root, key), connection.begin():
                return _apply(connection, data_dir, archive, attempt, checkpoint, package)
        except RunFailure as error:
            return _failed(connection, attempt, checkpoint, error)
        except (DataError, IntegrityError):
            _failed(connection, attempt, checkpoint, RunFailure("payload_invalid"))
            raise


def _commit(
    archive: Archive,
    key: BatchKey,
    profile: PackageProfile,
    adapter: PackageAdapter,
    options: dict[str, JsonValue],
    code: str,
    files: dict[str, bytes],
    snapshot: str,
) -> ArchivedPackage:
    profile.layout.validate_files(files)
    projection = adapter.prepare(files, key.source_id, options)
    recipe = Recipe(
        entry_point=profile.entry_point,
        options=options,
        layout=profile.layout,
        snapshot=snapshot,
        unpacked_bytes=sum(map(len, files.values())),
        files=len(files),
    )
    capture = commit_package(
        archive,
        key,
        recipe,
        files,
        projection,
        profile.registration.config_digest,
        code,
        profile.retention_days,
    )
    return ArchivedPackage(capture, snapshot, projection)


def _failed(
    connection: Connection, attempt: Attempt, checkpoint: RowMapping | None, error: RunFailure
) -> dict[str, object]:
    with connection.begin():
        revision = _revision(checkpoint)
        return finish(connection, attempt, Metrics(), error.status, revision, error.code)


def _name_loads(connection: Connection, archive: Archive, source_id: str) -> None:
    """Name every package that the database holds, so that a rebuild loads them."""
    try:
        name_loaded(archive.root, source_id, loaded_batches(connection, source_id))
    except (ArchiveError, OSError) as error:
        _LOG.error("the names of the loaded packages of %s cannot be kept: %s", source_id, error)
        raise RunFailure("integrity_lost") from None


def _revision(checkpoint: RowMapping | None) -> int:
    return INITIAL_REVISION if checkpoint is None else int(checkpoint["revision"])


def _unchanged(
    connection: Connection,
    archive: Archive,
    attempt: Attempt,
    checkpoint: RowMapping | None,
    snapshot: str,
    profile: PackageProfile,
    code: str,
) -> bool:
    if checkpoint is None:
        return False
    source = attempt.stream.source_id
    record_id: str | None
    if checkpoint["cursor_token"] == snapshot:
        prior = checkpoint_batch(connection, attempt, checkpoint)
        record_id = package_record_id(archive, batch_key(source, prior))
    elif (
        profile.layout.csv_dialect is None
        or (record_id := snapshot_record(connection, source, snapshot)) is None
    ):
        return False
    try:
        capture = archive.metadata(record_id)
    except ArchiveError as error:
        if error.code == "capture_tombstoned":
            return False
        raise
    if (capture.config_sha256, capture.code_sha256) != (profile.registration.config_digest, code):
        return False
    archive.replay(record_id, None)
    return True


def _stays_out(archive: Archive, source_id: str, snapshot: str) -> bool:
    """Whether this package was purged, no kept capture holds it and no rule admits it again."""
    named = archive.captures_named(source_id, package_key(snapshot))
    captures = [located.entry for located in named]
    if not any(is_purged(archive.root, item.record_id) for item in captures):
        return False
    scope = deletion_scope(source_id)
    return all(map(archive.is_tombstoned, captures)) and not read_rules(archive.root).readmits(
        scope, datetime.now(UTC)
    )


def _without_load(
    connection: Connection,
    data_dir: Path,
    archive: Archive,
    attempt: Attempt,
    checkpoint: RowMapping | None,
    *,
    known: bool,
) -> dict[str, object]:
    """The result of files that KN holds, or whose purged content stays out.

    Nothing archives them, so their time is kept for the replay of an older package.
    """
    if checkpoint is not None:
        prior = checkpoint_batch(connection, attempt, checkpoint)
        note_unchanged(archive, attempt, prior, datetime.now(UTC))
    if known:
        return finish(connection, attempt, Metrics(), "not_modified", _revision(checkpoint))
    report = purged_report()
    result = finish(connection, attempt, Metrics(), "partial", _revision(checkpoint))
    report.write(data_dir, attempt.run_id, attempt.number)
    return {**result, "quality": report.summary()}


def _committed_record(archive: Archive, key: BatchKey) -> str | None:
    try:
        return package_record_id(archive, key)
    except ArchiveError as error:
        if error.code != "archive_file_missing":
            raise
        return None


def _read_archived(archive: Archive, record_id: str, *, key: BatchKey) -> ArchivedPackage:
    capture, recipe, files = read_package(archive, record_id)
    if capture.batch != key or capture.key != package_key(recipe.snapshot):
        raise ArchiveError("package_capture")
    try:
        if recipe.layout is not None:
            recipe.layout.validate_files(files)
        adapter = resolve_adapter(recipe.entry_point, key.domain)
        projection = adapter.prepare(files, key.source_id, recipe.options)
    except (CrawlerConfigError, PackageError):
        raise ArchiveError("package_projection") from None
    if projection.origin_uri != capture.origin_uri or projection.access != capture.retention.access:
        raise ArchiveError("package_provenance")
    return ArchivedPackage(capture, recipe.snapshot, projection)


def _apply(
    connection: Connection,
    data_dir: Path,
    archive: Archive,
    attempt: Attempt,
    checkpoint: RowMapping | None,
    package: ArchivedPackage,
) -> dict[str, object]:
    identity_lock(connection)
    capture = package.capture
    if not attempt.restoring:
        check_retained_source(archive, attempt.stream.source_id)
    if archive.is_tombstoned(capture):
        raise RunFailure("integrity_lost")
    key = capture.batch
    revision = _revision(checkpoint)
    if batch_applied(connection, attempt.stream, key):
        return finish(connection, attempt, Metrics(), "skipped", revision)
    if checkpoint is not None:
        prior = checkpoint_batch(connection, attempt, checkpoint)
        if replays_older(archive, attempt, key, capture.fetched_at, prior):
            return finish(connection, attempt, Metrics(), "skipped", revision)
    loaded = package.projection.load(connection, capture)
    if loaded.restored and not attempt.restoring:
        # A rebuild applies every decision after its loads.
        reapply(connection, data_dir, loaded.restored)
    details = dict(loaded.details)
    if loaded.report is not None:
        details["report"] = str(publish_report(data_dir, key, loaded.report))
    register_batch(connection, attempt, key, capture.fetched_at)
    advance = Advance(
        attempt.run_id, key.batch_id, "snapshot_hash", package.snapshot, capture.fetched_at
    )
    revision = advance_checkpoint(connection, attempt.stream, advance, expected_revision=revision)
    metrics = Metrics(record_count=package.projection.record_count)
    finished = finish(connection, attempt, metrics, "success", revision)
    if not attempt.restoring:
        _name_loads(connection, archive, key.source_id)
    return {
        **finished,
        **details,
        "archive_run_id": key.run_id,
        "archive_batch_id": key.batch_id,
        "archive_record_id": capture.record_id,
        "snapshot_identity": package.snapshot,
    }


def replay_package(
    connection: Connection, data_dir: Path, archive: Archive, capture: Metadata
) -> None:
    """Restore a committed package projection and its checkpoint, if a run loaded the package.

    Without a history of the source every kept package is loaded. One that the database refuses was
    never loaded, so it is left out then.
    """
    key = capture.batch
    runs = loaded_runs(archive.root, key.source_id)
    if runs is not None and key.run_id not in runs:
        _LOG.info("no run loaded package %s of %s; it stays out", key.run_id, key.source_id)
        return
    record_id = package_record_id(archive, key)
    try:
        package = _read_archived(archive, record_id, key=key)
    except ArchiveError as error:
        if error.code != "capture_tombstoned":
            raise
        return
    registration = PackageStream.for_source(key.source_id, capture.config_sha256)
    attempt = register(
        connection, registration, capture.code_sha256, key.run_id, restored_at=capture.fetched_at
    )
    checkpoint = latest_checkpoint(connection, attempt.stream)
    try:
        with connection.begin_nested():
            _apply(connection, data_dir, archive, attempt, checkpoint, package)
    except (RunFailure, DataError, IntegrityError) as error:
        if runs is not None:
            raise
        failure = error if isinstance(error, RunFailure) else RunFailure("payload_invalid")
        finish(connection, attempt, Metrics(), failure.status, _revision(checkpoint), failure.code)
        _LOG.warning(
            "package %s of %s cannot be loaded (%s); it stays out",
            key.run_id,
            key.source_id,
            failure.code,
        )
