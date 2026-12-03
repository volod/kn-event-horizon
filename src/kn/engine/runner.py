"""Run or replay a single archived snapshot through the registered loader."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from pydantic import TypeAdapter
from sqlalchemy.engine import Connection, RowMapping

from kn.archive import Archive
from kn.archive.model import BatchKey, Segment
from kn.db.connection import engine_from_env
from kn.engine.adapter import Adapter, engine_code_digests, load_adapter
from kn.engine.archived import ArchivedPages
from kn.engine.attempts import Attempt, finish, register, source_lock
from kn.engine.batch import map_pages
from kn.engine.captures import SNAPSHOT_BATCH, archived_snapshot
from kn.engine.checkpoints import INITIAL_REVISION, Advance, advance_checkpoint, latest_checkpoint
from kn.engine.http.usage import RequestUsage
from kn.engine.loader import load_records
from kn.engine.outcomes import Metrics, RunFailure, Status
from kn.engine.packages.profile import BULK_FILE
from kn.engine.packages.runner import package_operation
from kn.engine.profile import SnapshotProfile, deployed_contracts, http_profile
from kn.engine.quality.report import BatchStop, QualityReport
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
        run = _Run(connection, data_dir, archive, profile, adapter, attempt)
        return _run(run, key, checkpoint)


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
        capture = archived_snapshot(archive, profile, key, code_digest, usage).first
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


@dataclass(frozen=True, slots=True)
class _Run:
    connection: Connection
    data_dir: Path
    archive: Archive
    profile: SnapshotProfile
    adapter: Adapter
    attempt: Attempt


def _run(run: _Run, key: BatchKey, checkpoint: RowMapping | None) -> dict[str, object]:
    connection, profile, attempt = run.connection, run.profile, run.attempt
    metrics = Metrics()
    report: QualityReport | None = None
    revision = checkpoint["revision"] if checkpoint is not None else INITIAL_REVISION
    try:
        usage = (
            RequestUsage(connection, attempt, profile.http, metrics)
            if attempt.mode == "fetch"
            else None
        )
        prior = _conditional_batch(connection, profile, attempt, checkpoint)
        archived = archived_snapshot(
            run.archive, profile, key, run.adapter.code_digest, usage, prior, _counter(run.adapter)
        )
        with connection.begin():
            skip = _skip_status(connection, run.archive, attempt, key, archived, checkpoint)
            if skip is not None:
                return finish(connection, attempt, metrics, skip, revision)
            try:
                batch = map_pages(profile, run.adapter.parse, archived.pages, archived.failure)
            except BatchStop as stop:
                report = stop.report
                raise
            report = batch.report
            metrics.record_count = batch.records
            metrics.quarantine_count = len(report.quarantined)
            journal = Journal(run.data_dir)
            loaded = load_records(connection, journal, batch.groups, deployed_contracts())
            metrics.claim_count = loaded.claims
            if loaded.unresolved_relations:
                report.note("relation_unresolved")
            loaded_at = datetime.now(UTC)
            register_batch(connection, attempt, key, loaded_at)
            if batch.failure is None:
                advance = Advance(
                    attempt.run_id, key.batch_id, "snapshot_hash", archived.token, loaded_at
                )
                revision = advance_checkpoint(
                    connection, attempt.stream, advance, expected_revision=revision
                )
            status: Status = "partial" if report.incomplete else "success"
            error = batch.failure.code if batch.failure is not None else None
            return _reported(
                run, report, finish(connection, attempt, metrics, status, revision, error)
            )
    except RunFailure as error:
        with connection.begin():
            result = finish(connection, attempt, metrics, error.status, revision, error.code)
        return _reported(run, report, result)


def _counter(adapter: Adapter) -> Callable[[bytes], int]:
    return lambda body: len(adapter.parse(body).records)


def _reported(
    run: _Run, report: QualityReport | None, result: dict[str, object]
) -> dict[str, object]:
    if report is None:
        return result
    report.write(run.data_dir, run.attempt.run_id, run.attempt.number)
    return {**result, "quality": report.summary()}


def _skip_status(
    connection: Connection,
    archive: Archive,
    attempt: Attempt,
    key: BatchKey,
    archived: ArchivedPages,
    checkpoint: RowMapping | None,
) -> Status | None:
    capture = archived.first
    if batch_applied(connection, attempt.stream, key):
        return "skipped"
    if capture.status == 304:
        return "skipped" if attempt.mode == "replay" else "not_modified"
    if checkpoint is None:
        return None
    if checkpoint["cursor_strategy"] != "snapshot_hash":
        raise RunFailure("integrity_lost", "blocked")
    same_payload = checkpoint["cursor_token"] == archived.token
    if not same_payload and attempt.mode == "fetch":
        return None
    previous = checkpoint_batch(connection, attempt, checkpoint)
    if same_payload and (previous["config_sha256"], previous["code_sha256"]) == (
        capture.config_sha256,
        capture.code_sha256,
    ):
        return "not_modified"
    if attempt.mode == "replay" and archived.fetched_at < archive_time(archive, key, previous):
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
