"""Shared transaction for applying a committed snapshot."""

import logging
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from sqlalchemy.engine import Connection, RowMapping

from kn.archive import Archive
from kn.archive.model import ArchiveError, BatchKey, Metadata
from kn.contracts.model import Contract
from kn.engine.adapter import Adapter, load_adapter
from kn.engine.archived import ArchivedPages
from kn.engine.attempts import AttemptProfile, finish, register
from kn.engine.batch import MappedBatch, map_pages
from kn.engine.checkpoints import INITIAL_REVISION, Advance, advance_checkpoint, latest_checkpoint
from kn.engine.first_runs import name_silent_load
from kn.engine.loader import Loaded, load_records
from kn.engine.mapping.model import Problem
from kn.engine.outcomes import CONTENT_PURGED, Metrics, RunFailure, Status
from kn.engine.profile import MappingProfile
from kn.engine.quality.report import BatchStop, QualityReport
from kn.engine.replay_order import RENEWALS, Journaled
from kn.engine.retained import check_retained_source, purged_report
from kn.engine.snapshot_skip import SnapshotRun, skip_status
from kn.engine.snapshot_state import batch_applied, register_batch
from kn.identity.journal import Journal
from kn.identity.store import lock as identity_lock

_LOG = logging.getLogger(__name__)


class ReplayProfile(MappingProfile, AttemptProfile, Protocol):
    """Both archived mapping and attempt registration use the same source profile."""

    @property
    def entry_point(self) -> str: ...


def restore_snapshot(
    connection: Connection,
    data_dir: Path,
    archive: Archive,
    capture: Metadata,
    profile: ReplayProfile,
    contracts: Sequence[Contract],
    read: Callable[[Adapter], ArchivedPages],
    *,
    journaled: Journaled,
) -> None:
    adapter = load_adapter(profile.entry_point)
    key = capture.batch
    attempt = register(
        connection, profile, capture.code_sha256, key.run_id, restored_at=capture.fetched_at
    )
    checkpoint = latest_checkpoint(connection, attempt.stream)
    run = SnapshotRun(connection, data_dir, archive, profile, adapter, attempt, journaled)
    run_snapshot(run, key, checkpoint, contracts, lambda _: read(adapter))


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
    restoring = attempt.restoring
    transaction = connection.begin_nested if restoring else connection.begin
    try:
        archived = acquire(metrics)
        with transaction():
            identity_lock(connection)
            _check_retained(run, key, archived)
            applied = batch_applied(connection, attempt.stream, key)
            skip = skip_status(run, key, archived, checkpoint, applied)
            if skip is not None:
                return _skipped(run, metrics, skip, revision)
            try:
                batch = map_pages(profile, run.adapter.parse, archived.pages, archived.failure)
            except BatchStop as stop:
                report = stop.report
                raise
            report = batch.report
            if restoring and run.journaled is None:
                # The database never loaded it. A rebuild repeats the history and adds nothing.
                return finish(connection, attempt, metrics, "not_modified", revision)
            journal = Journal(run.data_dir)
            loaded = load_records(
                connection,
                journal,
                run.archive,
                batch.groups,
                contracts,
                restoring=restoring,
                journaled=run.journaled,
            )
            _report_loaded(report, loaded)
            metrics.record_count = batch.records - len(loaded.left_out)
            metrics.quarantine_count = len(report.quarantined)
            metrics.claim_count = loaded.claims
            loaded_at = archived.fetched_at if restoring else datetime.now(UTC)
            if not applied:
                advance = Advance(
                    attempt.run_id, key.batch_id, "snapshot_hash", archived.token, loaded_at
                )
                revision = _register(run, key, batch, advance, checkpoint)
            status: Status = "partial" if report.incomplete else "success"
            error = batch.failure.code if batch.failure is not None else None
            result = finish(connection, attempt, metrics, status, revision, error)
            result = _reported(run, report, result, restoring)
            _name_if_silent(run, key, batch, journal)
            return result
    except RunFailure as error:
        with transaction():
            result = finish(connection, attempt, metrics, error.status, revision, error.code)
        return _reported(run, report, result, restoring)
    except ArchiveError as error:
        if not restoring or error.code != "capture_tombstoned":
            raise
        with transaction():
            return finish(connection, attempt, metrics, "skipped", revision)


def _skipped(
    run: SnapshotRun, metrics: Metrics, status: Status, revision: int
) -> dict[str, object]:
    """Load nothing. The run is `partial` while purged content of the page stays out."""
    result = finish(run.connection, run.attempt, metrics, status, revision)
    report = purged_report() if status == "partial" else None
    return _reported(run, report, result, run.attempt.restoring)


def _check_retained(run: SnapshotRun, key: BatchKey, archived: ArchivedPages) -> None:
    if not run.attempt.restoring:
        check_retained_source(run.archive, key.source_id)
    captures = (
        (page.capture for page in archived.pages)
        if run.attempt.restoring
        else run.archive.batch(key).captures
    )
    if any(run.archive.is_tombstoned(capture) for capture in captures):
        raise RunFailure("integrity_lost")


def _register(
    run: SnapshotRun,
    key: BatchKey,
    batch: MappedBatch,
    advance: Advance,
    checkpoint: RowMapping | None,
) -> int:
    """The checkpoint revision after a first load.

    An incomplete listing does not advance it, nor a kept copy of a page that changed since.
    """
    register_batch(run.connection, run.attempt, key, advance.advanced_at)
    revision, current = INITIAL_REVISION, None
    if checkpoint is not None:
        revision, current = checkpoint["revision"], checkpoint["cursor_token"]
    moves = run.journaled not in RENEWALS or current in {None, advance.position}
    if batch.failure is not None or not moves:
        return revision
    return advance_checkpoint(
        run.connection, run.attempt.stream, advance, expected_revision=revision
    )


def _name_if_silent(run: SnapshotRun, key: BatchKey, batch: MappedBatch, journal: Journal) -> None:
    """Name the load of a page without a valid record, which the identity journal does not cite.

    Without the name a rebuild would leave the page out, so a load that cannot write it fails.
    """
    if batch.records:
        return
    try:
        name_silent_load(run.data_dir, key, len(journal.read()))
    except (ArchiveError, OSError) as error:
        if run.attempt.restoring:
            raise
        _LOG.error("the silent load of %s cannot be kept: %s", key.source_id, error)
        raise RunFailure("integrity_lost") from None


def _report_loaded(report: QualityReport, loaded: Loaded) -> None:
    """What the load left out, and why."""
    if loaded.unresolved_relations:
        report.note("relation_unresolved")
    if loaded.withheld:
        report.note(CONTENT_PURGED)
    if loaded.incomplete_rows:
        report.note("row_incomplete")
    if loaded.unknown_classifications:
        report.note("classification_unknown")
    for left in loaded.left_out:
        evidence = left.item.delivery.archive_record_id
        report.quarantine(left.item.locator, evidence, (Problem(left.rule),))


def _reported(
    run: SnapshotRun, report: QualityReport | None, result: dict[str, object], restoring: bool
) -> dict[str, object]:
    if report is None:
        return result
    if not restoring:
        report.write(run.data_dir, run.attempt.run_id, run.attempt.number)
    return {**result, "quality": report.summary()}
