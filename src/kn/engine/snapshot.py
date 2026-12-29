"""Shared transaction for applying a committed snapshot."""

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from sqlalchemy.engine import Connection, RowMapping

from kn.archive import Archive
from kn.archive.model import ArchiveError, BatchKey, Metadata
from kn.contracts.model import Contract
from kn.engine.adapter import Adapter, load_adapter
from kn.engine.archived import ArchivedPages
from kn.engine.attempts import Attempt, AttemptProfile, finish, register
from kn.engine.batch import MappedBatch, map_pages
from kn.engine.checkpoints import INITIAL_REVISION, Advance, advance_checkpoint, latest_checkpoint
from kn.engine.decisions import LeftOut
from kn.engine.loader import load_records
from kn.engine.mapping.model import Problem
from kn.engine.outcomes import Metrics, RunFailure, Status
from kn.engine.profile import MappingProfile
from kn.engine.quality.report import BatchStop, QualityReport
from kn.engine.snapshot_state import (
    batch_applied,
    batch_key,
    checkpoint_batch,
    left_records_out,
    register_batch,
    replays_older,
)
from kn.identity.journal import Journal
from kn.identity.matching.former import reopened
from kn.identity.state import State
from kn.identity.store import lock as identity_lock


@dataclass(frozen=True, slots=True)
class SnapshotRun:
    connection: Connection
    data_dir: Path
    archive: Archive
    profile: MappingProfile
    adapter: Adapter
    attempt: Attempt
    # Whether the identity journal cites the batch, so that a rebuild loads it again.
    journaled: bool = False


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
    journaled: bool,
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
            skip = _skip_status(run, key, archived, checkpoint, applied)
            if skip is not None:
                return finish(connection, attempt, metrics, skip, revision)
            try:
                batch = map_pages(profile, run.adapter.parse, archived.pages, archived.failure)
            except BatchStop as stop:
                report = stop.report
                raise
            report = batch.report
            journal = Journal(run.data_dir)
            loaded = load_records(
                connection, journal, run.archive, batch.groups, contracts, restoring=restoring
            )
            _report_left_out(report, loaded.left_out)
            metrics.record_count = batch.records - len(loaded.left_out)
            metrics.quarantine_count = len(report.quarantined)
            metrics.claim_count = loaded.claims
            if loaded.unresolved_relations:
                report.note("relation_unresolved")
            loaded_at = archived.fetched_at if restoring else datetime.now(UTC)
            if not applied:
                advance = Advance(
                    attempt.run_id, key.batch_id, "snapshot_hash", archived.token, loaded_at
                )
                revision = _register(run, key, batch, advance, revision)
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
    except ArchiveError as error:
        if not restoring or error.code != "capture_tombstoned":
            raise
        with transaction():
            return finish(connection, attempt, metrics, "skipped", revision)


def _check_retained(run: SnapshotRun, key: BatchKey, archived: ArchivedPages) -> None:
    captures = (
        (page.capture for page in archived.pages)
        if run.attempt.restoring
        else run.archive.batch(key).captures
    )
    if any(run.archive.is_tombstoned(capture) for capture in captures):
        raise RunFailure("integrity_lost")


def _register(
    run: SnapshotRun, key: BatchKey, batch: MappedBatch, advance: Advance, revision: int
) -> int:
    """The checkpoint revision after a first load. An incomplete listing does not advance it."""
    register_batch(run.connection, run.attempt, key, advance.advanced_at)
    if batch.failure is not None:
        return revision
    return advance_checkpoint(
        run.connection, run.attempt.stream, advance, expected_revision=revision
    )


def _report_left_out(report: QualityReport, records: Iterable[LeftOut]) -> None:
    for left in records:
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


def _skip_status(
    run: SnapshotRun,
    key: BatchKey,
    archived: ArchivedPages,
    checkpoint: RowMapping | None,
    applied: bool,
) -> Status | None:
    connection, attempt, capture = run.connection, run.attempt, archived.first
    if applied and not _repeats_last(run, key, archived, checkpoint):
        return "skipped"
    if capture.status == 304:
        return "skipped" if attempt.mode == "replay" else "not_modified"
    if checkpoint is None or applied:
        return None
    if checkpoint["cursor_strategy"] != "snapshot_hash":
        raise RunFailure("integrity_lost", "blocked")
    same_payload = checkpoint["cursor_token"] == archived.token
    if not same_payload and attempt.mode == "fetch":
        return None
    previous = checkpoint_batch(connection, attempt, checkpoint)
    if (
        same_payload
        and (previous["config_sha256"], previous["code_sha256"])
        == (capture.config_sha256, capture.code_sha256)
        and not _completes(run, archived, checkpoint)
    ):
        return "not_modified"
    older = replays_older(run.archive, attempt, key, archived.fetched_at, previous)
    return "skipped" if older else None


def _repeats_last(
    run: SnapshotRun, key: BatchKey, archived: ArchivedPages, checkpoint: RowMapping | None
) -> bool:
    """Whether a replay loads the last batch again. An earlier one would replace newer records."""
    if checkpoint is None or run.attempt.restoring:
        return False
    previous = checkpoint_batch(run.connection, run.attempt, checkpoint)
    last = batch_key(run.attempt.stream.source_id, previous)
    return last == key and _completes(run, archived, checkpoint)


def holds_reopened(run: SnapshotRun, archived: ArchivedPages, state: State) -> bool:
    """Whether the pages state a record that its restored object takes again.

    A record that the source has dropped waits for its return, and the pages need no second load.
    """
    waiting = reopened(state, run.attempt.stream.source_id)
    if not waiting:
        return False
    batch = map_pages(run.profile, run.adapter.parse, archived.pages, archived.failure)
    return any(item.observation.record in waiting for _, items in batch.groups for item in items)


def _completes(run: SnapshotRun, archived: ArchivedPages, checkpoint: RowMapping) -> bool:
    """Whether an unchanged page still has a record to load, which the last batch left out.

    Its object was restored since. The journal names the captures of such a load, so a rebuild
    repeats it, and a load that stopped is completed.
    """
    if run.attempt.restoring:
        return run.journaled
    if not left_records_out(run.connection, run.attempt, checkpoint):
        return False
    state = Journal(run.data_dir).state()
    if holds_reopened(run, archived, state):
        return True
    captures = {page.capture.record_id for page in archived.pages}
    return not batch_applied(run.connection, run.attempt.stream, archived.first.batch) and any(
        event.evidence in captures for event in state.events
    )
