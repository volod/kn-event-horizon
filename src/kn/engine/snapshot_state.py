"""Loaded batch bookkeeping shared by snapshot acquisition and replay."""

from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.engine import Connection, RowMapping

from kn.archive import Archive
from kn.archive.model import ArchiveError, BatchKey
from kn.engine.attempts import Attempt
from kn.engine.checkpoints import StreamKey
from kn.engine.last_unchanged import last_unchanged, record_unchanged
from kn.engine.outcomes import RunFailure
from kn.engine.state import ATTEMPTS, BATCHES, state_table


def batch_applied(connection: Connection, stream: StreamKey, key: BatchKey) -> bool:
    table = state_table(BATCHES)
    applied = sa.select(table.c.run_id).filter_by(
        **stream.columns(), archive_run_id=key.run_id, archive_batch_id=key.batch_id
    )
    return connection.scalar(applied) is not None


def checkpoint_batch(
    connection: Connection, attempt: Attempt, checkpoint: RowMapping
) -> RowMapping:
    batch = state_table(BATCHES)
    attempts = state_table(ATTEMPTS)
    attempt_key = (*attempt.stream.columns(), "run_id", "attempt")
    joined = batch.join(
        attempts, sa.and_(*(batch.c[name] == attempts.c[name] for name in attempt_key))
    )
    query = sa.select(batch, attempts.c.config_sha256, attempts.c.code_sha256).select_from(joined)
    key = {
        **attempt.stream.columns(),
        "run_id": checkpoint["run_id"],
        "batch_id": checkpoint["batch_id"],
    }
    return (
        connection.execute(query.where(*(batch.c[name] == value for name, value in key.items())))
        .mappings()
        .one()
    )


def left_records_out(connection: Connection, attempt: Attempt, checkpoint: RowMapping) -> bool:
    """Whether the last loaded batch was partial. Only then can a record of it wait for its object."""
    previous = checkpoint_batch(connection, attempt, checkpoint)
    table = state_table(ATTEMPTS)
    key = {name: previous[name] for name in (*attempt.stream.columns(), "run_id", "attempt")}
    return connection.scalar(sa.select(table.c.status).filter_by(**key)) == "partial"


def batch_key(source: str, row: RowMapping) -> BatchKey:
    return BatchKey(
        domain=source.partition(":")[0],
        source_id=source,
        run_id=row["archive_run_id"],
        batch_id=row["archive_batch_id"],
    )


def loaded_batches(connection: Connection, source_id: str) -> set[BatchKey]:
    """Every archived batch of a source that the database holds."""
    table = state_table(BATCHES)
    query = sa.select(table.c.archive_run_id, table.c.archive_batch_id).filter_by(
        source_id=source_id
    )
    return {batch_key(source_id, row) for row in connection.execute(query).mappings()}


def replays_older(
    archive: Archive, attempt: Attempt, key: BatchKey, fetched_at: datetime, previous: RowMapping
) -> bool:
    """Whether an operator replays a batch that is older than what the source showed last.

    That is the last loaded batch, or a later fetch that found nothing new after it. The older batch
    would replace newer records. A rebuild replays the batches in the order of their loads, and
    a clock that was set back makes the later load look older.
    """
    if attempt.mode != "replay" or attempt.restoring:
        return False
    prior = batch_key(key.source_id, previous)
    try:
        shown = archive.batch(prior).last_capture_at
        again = last_unchanged(archive.root, prior)
        return fetched_at < (shown if again is None else max(shown, again))
    except (ArchiveError, OSError):
        raise RunFailure("integrity_lost") from None


def note_unchanged(
    archive: Archive, attempt: Attempt, previous: RowMapping, fetched_at: datetime
) -> None:
    """Keep the time of a fetch that found nothing new after the last loaded batch.

    A rebuild repeats the history and says nothing about the source.
    """
    if attempt.restoring:
        return
    prior = batch_key(attempt.stream.source_id, previous)
    try:
        record_unchanged(archive.root, prior, fetched_at, repair=attempt.mode == "fetch")
    except (ArchiveError, OSError):
        raise RunFailure("integrity_lost") from None


def register_batch(
    connection: Connection, attempt: Attempt, key: BatchKey, loaded_at: datetime
) -> None:
    connection.execute(
        state_table(BATCHES)
        .insert()
        .values(
            **attempt.key(),
            batch_id=key.batch_id,
            archive_run_id=key.run_id,
            archive_batch_id=key.batch_id,
            loaded_at=loaded_at,
        )
    )
