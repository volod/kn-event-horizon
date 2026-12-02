"""Run or replay a single archived snapshot through the registered loader."""

from datetime import UTC, datetime
from pathlib import Path

from pydantic import TypeAdapter
from sqlalchemy.engine import Connection, RowMapping

from kn.archive import Archive
from kn.archive.model import BatchKey, Metadata, Segment
from kn.db.connection import engine_from_env
from kn.engine.adapter import Adapter, engine_code_digests, load_adapter
from kn.engine.attempts import Attempt, finish, register, source_lock
from kn.engine.captures import SNAPSHOT_BATCH, archived_snapshot
from kn.engine.checkpoints import INITIAL_REVISION, Advance, advance_checkpoint, latest_checkpoint
from kn.engine.http.usage import RequestUsage
from kn.engine.loader import load_records
from kn.engine.outcomes import Metrics, RunFailure, Status
from kn.engine.packages.profile import BULK_FILE
from kn.engine.packages.runner import package_operation
from kn.engine.profile import SnapshotProfile, http_profile
from kn.engine.sampling import SamplingLedger
from kn.engine.snapshot_state import (
    archive_time,
    batch_applied,
    batch_key,
    checkpoint_batch,
    register_batch,
)
from kn.identity.journal import Journal
from kn.review.model import digest
from kn.sources.catalogue import require_source_decision
from kn.sources.config import load_runtime_config
from kn.sources.config.schema import CrawlerConfigError

_RUN_ID = TypeAdapter(Segment)


def source_operation(
    path: Path, data_dir: Path, *, archive_run_id: str | None = None
) -> dict[str, object]:
    config = load_runtime_config(path, allow_sampling=archive_run_id is None)
    if archive_run_id is not None:
        _RUN_ID.validate_python(archive_run_id)
    is_package = config["access"]["method"] == BULK_FILE
    profile = None if is_package else http_profile(config)
    engine = engine_from_env()
    try:
        with engine.connect() as connection:
            if profile is None:
                return package_operation(connection, config, data_dir, archive_run_id)
            return _http_operation(connection, profile, data_dir, archive_run_id)
    finally:
        engine.dispose()


def _http_operation(
    connection: Connection, profile: SnapshotProfile, data_dir: Path, archive_run_id: str | None
) -> dict[str, object]:
    with source_lock(connection, profile.stream):
        if profile.sampling is not None:
            return _run_sample(connection, profile)
        with connection.begin():
            require_source_decision(
                connection,
                profile.stream.source_id,
                profile.approver,
                profile.approval_reference,
                state="enabled",
            )
            adapter = load_adapter(profile.entry_point)
            archive = Archive.configured()
            attempt = register(connection, profile, adapter.code_digest, archive_run_id)
            checkpoint = latest_checkpoint(connection, profile.stream)
        key = _archive_key(profile, archive_run_id or attempt.run_id)
        return _run(
            connection, Journal(data_dir), archive, profile, adapter, attempt, key, checkpoint
        )


def _run_sample(connection: Connection, profile: SnapshotProfile) -> dict[str, object]:
    decision = profile.sampling
    assert decision is not None
    code_digest = digest({"mode": "sample", "engine": engine_code_digests()})
    with connection.begin():
        require_source_decision(
            connection,
            profile.stream.source_id,
            profile.approver,
            profile.approval_reference,
            state="sampling_authorized",
        )
        decision.check_expiry()
        archive = Archive.configured()
        attempt = register(connection, profile, code_digest, None)
    key = _archive_key(profile, attempt.run_id)
    metrics = Metrics()
    ledger = SamplingLedger(archive.root / "sampling-budget.sqlite3", decision)
    usage = RequestUsage(connection, attempt, profile.http, metrics, ledger)
    try:
        capture, _ = archived_snapshot(archive, profile, key, code_digest, usage)
    except RunFailure as error:
        with connection.begin():
            return finish(connection, attempt, metrics, error.status, INITIAL_REVISION, error.code)
    except CrawlerConfigError:
        with connection.begin():
            finish(connection, attempt, metrics, "blocked", INITIAL_REVISION, "permission_denied")
        raise
    with connection.begin():
        result = finish(connection, attempt, metrics, "success", INITIAL_REVISION)
    return {
        **result,
        "archive_run_id": key.run_id,
        "archive_batch_id": key.batch_id,
        "archive_record_id": capture.record_id,
    }


def _archive_key(profile: SnapshotProfile, run_id: str) -> BatchKey:
    source = profile.stream.source_id
    return BatchKey(
        domain=source.partition(":")[0], source_id=source, run_id=run_id, batch_id=SNAPSHOT_BATCH
    )


def _run(
    connection: Connection,
    journal: Journal,
    archive: Archive,
    profile: SnapshotProfile,
    adapter: Adapter,
    attempt: Attempt,
    key: BatchKey,
    checkpoint: RowMapping | None,
) -> dict[str, object]:
    metrics = Metrics()
    revision = checkpoint["revision"] if checkpoint is not None else INITIAL_REVISION
    try:
        usage = (
            RequestUsage(connection, attempt, profile.http, metrics)
            if attempt.mode == "fetch"
            else None
        )
        prior = _conditional_batch(connection, profile, attempt, checkpoint)
        capture, payload = archived_snapshot(
            archive, profile, key, adapter.code_digest, usage, prior
        )
        with connection.begin():
            skip = _skip_status(connection, archive, attempt, key, capture, checkpoint)
            if skip is not None:
                return finish(connection, attempt, metrics, skip, revision)
            identity, records = adapter.records_and_claims(profile, capture, payload)
            metrics.record_count = len(records)
            metrics.claim_count = load_records(connection, journal, identity, records)
            loaded_at = datetime.now(UTC)
            register_batch(connection, attempt, key, loaded_at)
            advance = Advance(
                attempt.run_id, key.batch_id, "snapshot_hash", capture.payload_sha256, loaded_at
            )
            revision = advance_checkpoint(
                connection, attempt.stream, advance, expected_revision=revision
            )
            return finish(connection, attempt, metrics, "success", revision)
    except RunFailure as error:
        with connection.begin():
            return finish(connection, attempt, metrics, error.status, revision, error.code)


def _skip_status(
    connection: Connection,
    archive: Archive,
    attempt: Attempt,
    key: BatchKey,
    capture: Metadata,
    checkpoint: RowMapping | None,
) -> Status | None:
    if batch_applied(connection, attempt.stream, key):
        return "skipped"
    if capture.status == 304:
        return "skipped" if attempt.mode == "replay" else "not_modified"
    if checkpoint is None:
        return None
    if checkpoint["cursor_strategy"] != "snapshot_hash":
        raise RunFailure("integrity_lost", "blocked")
    same_payload = checkpoint["cursor_token"] == capture.payload_sha256
    if not same_payload and attempt.mode == "fetch":
        return None
    previous = checkpoint_batch(connection, attempt, checkpoint)
    if same_payload and (previous["config_sha256"], previous["code_sha256"]) == (
        capture.config_sha256,
        capture.code_sha256,
    ):
        return "not_modified"
    if attempt.mode == "replay" and capture.fetched_at < archive_time(archive, key, previous):
        return "skipped"
    return None


def _conditional_batch(
    connection: Connection,
    profile: SnapshotProfile,
    attempt: Attempt,
    checkpoint: RowMapping | None,
) -> BatchKey | None:
    if (
        attempt.mode != "fetch"
        or checkpoint is None
        or not (profile.http.etag or profile.http.last_modified)
    ):
        return None
    with connection.begin():
        previous = checkpoint_batch(connection, attempt, checkpoint)
    return batch_key(profile.stream.source_id, previous)
