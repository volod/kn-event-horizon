"""Whether a captured snapshot says anything that a load would add."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from sqlalchemy.engine import Connection, RowMapping

from kn.archive import Archive
from kn.archive.model import BatchKey
from kn.archive.rules import read_rules
from kn.engine.adapter import Adapter
from kn.engine.archived import ArchivedPages
from kn.engine.attempts import Attempt
from kn.engine.batch import map_pages
from kn.engine.outcomes import RunFailure, Status
from kn.engine.profile import MappingProfile
from kn.engine.replay_order import RENEWALS, Journaled
from kn.engine.retained import is_batch_retained, withheld_claims
from kn.engine.snapshot_state import (
    batch_applied,
    batch_key,
    checkpoint_batch,
    left_records_out,
    note_unchanged,
    replays_older,
)
from kn.identity.journal import Journal
from kn.identity.matching.former import reopened
from kn.identity.state import State


@dataclass(frozen=True, slots=True)
class SnapshotRun:
    connection: Connection
    data_dir: Path
    archive: Archive
    profile: MappingProfile
    adapter: Adapter
    attempt: Attempt
    # How the identity journal cites the batch that a rebuild or a sweep loads.
    journaled: Journaled = None


def skip_status(
    run: SnapshotRun,
    key: BatchKey,
    archived: ArchivedPages,
    checkpoint: RowMapping | None,
    applied: bool,
) -> Status | None:
    """The outcome without a load, or none. It is `partial` while purged content stays out."""
    connection, attempt, capture = run.connection, run.attempt, archived.first
    if applied and not _repeats_last(run, key, archived, checkpoint):
        return "skipped"
    if capture.status == 304:
        return (
            "skipped"
            if attempt.mode == "replay"
            else _unchanged(run, checkpoint, archived.fetched_at)
        )
    if checkpoint is None or applied or run.journaled in RENEWALS:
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
        and not lost_content(run, previous, archived.fetched_at)
    ):
        return _unchanged(run, checkpoint, archived.fetched_at)
    older = replays_older(run.archive, attempt, key, archived.fetched_at, previous)
    return "skipped" if older else None


def lost_content(run: SnapshotRun, previous: RowMapping, at: datetime) -> bool:
    """Whether the last batch no longer stands for its content, so that a capture of now adds some.

    Its captures were withdrawn, or a rule now admits what stayed out of it after a purge.
    """
    key = batch_key(run.attempt.stream.source_id, previous)
    if not is_batch_retained(run.archive, key):
        return True
    rules = read_rules(run.archive.root)
    if not rules.readmitted or not withheld_claims(run.connection, run.archive, (key,)):
        return False
    first = run.archive.metadata(run.archive.batch(key).captures[0].record_id)
    return rules.readmits(first.retention.deletion_scope, at)


def _unchanged(run: SnapshotRun, checkpoint: RowMapping | None, fetched_at: datetime) -> Status:
    """The outcome of a page that says nothing new. A later replay of an older page has to know it."""
    if checkpoint is None:
        return "not_modified"
    previous = checkpoint_batch(run.connection, run.attempt, checkpoint)
    note_unchanged(run.archive, run.attempt, previous, fetched_at)
    key = batch_key(run.attempt.stream.source_id, previous)
    return "partial" if withheld_claims(run.connection, run.archive, (key,)) else "not_modified"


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
        return run.journaled not in {None, "first"}
    if not left_records_out(run.connection, run.attempt, checkpoint):
        return False
    state = Journal(run.data_dir).state()
    if holds_reopened(run, archived, state):
        return True
    captures = {page.capture.record_id for page in archived.pages}
    return not batch_applied(run.connection, run.attempt.stream, archived.first.batch) and any(
        event.evidence in captures for event in state.events
    )
