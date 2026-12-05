"""Shared transaction for applying a committed snapshot."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.engine import Connection, RowMapping

from kn.archive import Archive
from kn.archive.model import BatchKey
from kn.contracts.model import Contract
from kn.engine.adapter import Adapter
from kn.engine.archived import ArchivedPages
from kn.engine.attempts import Attempt, finish
from kn.engine.batch import map_pages
from kn.engine.checkpoints import INITIAL_REVISION, Advance, advance_checkpoint
from kn.engine.loader import load_records
from kn.engine.outcomes import Metrics, RunFailure, Status
from kn.engine.profile import MappingProfile
from kn.engine.quality.report import BatchStop, QualityReport
from kn.engine.snapshot_state import archive_time, batch_applied, checkpoint_batch, register_batch
from kn.identity.journal import Journal
from kn.identity.store import lock as identity_lock


@dataclass(frozen=True, slots=True)
class SnapshotRun:
    connection: Connection
    data_dir: Path
    archive: Archive
    profile: MappingProfile
    adapter: Adapter
    attempt: Attempt


def run_snapshot(
    run: SnapshotRun,
    key: BatchKey,
    checkpoint: RowMapping | None,
    contracts: Sequence[Contract],
    acquire: Callable[[Metrics], ArchivedPages],
) -> dict[str, object]:
    connection, profile, attempt = run.connection, run.profile, run.attempt
    metrics = Metrics()
    report: QualityReport | None = None
    revision = checkpoint["revision"] if checkpoint is not None else INITIAL_REVISION
    restoring = connection.in_transaction()
    transaction = connection.begin_nested if restoring else connection.begin
    try:
        archived = acquire(metrics)
        with transaction():
            identity_lock(connection)
            captures = (
                (page.capture for page in archived.pages)
                if restoring
                else run.archive.batch(key).captures
            )
            if any(run.archive.is_tombstoned(capture) for capture in captures):
                raise RunFailure("integrity_lost")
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
            loaded = load_records(connection, journal, batch.groups, contracts)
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
                run,
                report,
                finish(connection, attempt, metrics, status, revision, error),
                restoring,
            )
    except RunFailure as error:
        with transaction():
            result = finish(connection, attempt, metrics, error.status, revision, error.code)
        return _reported(run, report, result, restoring)


def _reported(
    run: SnapshotRun, report: QualityReport | None, result: dict[str, object], restoring: bool
) -> dict[str, object]:
    if report is None:
        return result
    if not restoring:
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
