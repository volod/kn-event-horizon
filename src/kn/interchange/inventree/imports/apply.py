"""Apply one archived import with its attempt, batch and checkpoint in one transaction."""

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.engine import Connection, RowMapping

from kn.archive import Archive
from kn.contracts.model import Contract
from kn.engine.attempts import Attempt, finish
from kn.engine.checkpoints import INITIAL_REVISION, Advance, advance_checkpoint
from kn.engine.outcomes import ErrorCode, Metrics, RunFailure, Status
from kn.engine.quality.report import QualityReport
from kn.engine.snapshot_state import archive_time, batch_applied, checkpoint_batch, register_batch
from kn.engine.state import ATTEMPTS, state_table
from kn.identity.journal import Journal
from kn.identity.store import lock as identity_lock
from kn.interchange.inventree.crosswalks import load_crosswalks
from kn.interchange.inventree.imports import ledger
from kn.interchange.inventree.imports.batch import Collected
from kn.interchange.inventree.imports.fingerprint import content_token
from kn.interchange.inventree.imports.load import Outcome, load_import, loaded_until
from kn.interchange.inventree.imports.report import report_path
from kn.interchange.inventree.imports.source import InstanceSource
from kn.interchange.load import load


@dataclass(frozen=True, slots=True)
class ImportRun:
    connection: Connection
    root: Path
    data_dir: Path
    archive: Archive
    source: InstanceSource
    attempt: Attempt
    checkpoint: RowMapping | None
    metrics: Metrics

    @property
    def revision(self) -> int:
        return INITIAL_REVISION if self.checkpoint is None else int(self.checkpoint["revision"])

    def load(self, collected: Collected, contracts: tuple[Contract, ...]) -> dict[str, object]:
        connection = self.connection
        transaction = connection.begin_nested if self.attempt.restoring else connection.begin
        try:
            with transaction():
                identity_lock(connection)
                # A sweep holds the same lock, so nothing is withdrawn between this check and the load.
                if collected.withdrawn_since(self.archive):
                    raise RunFailure("integrity_lost")
                return self._apply(collected, contracts)
        except RunFailure as error:
            with transaction():
                return self._finish(error.status, self.revision, error.code)
        # Any other error can come after the identity journal grew, so the attempt stays open:
        # the next run resumes this archived import and completes its claims.

    def _apply(self, collected: Collected, contracts: tuple[Contract, ...]) -> dict[str, object]:
        current = ledger.view(self.data_dir, self.source.instance_id)
        token = content_token(
            collected, current, load_crosswalks(self.root, self.source.instance_id)
        )
        skip = self._skip_status(collected, token, current.unplaced)
        if skip is not None:
            return self._finish(skip, self.revision)
        quality = QualityReport(records=sum(map(len, collected.items.values())))
        quality.assess(self.source.quality, complete=self.source.overlap is None)
        outcome = load_import(
            self.connection,
            self.root,
            self.data_dir,
            self.archive,
            self.source,
            collected,
            load(self.root),
            contracts,
        )
        self.metrics.record_count = sum(outcome.report.loaded.values())
        self.metrics.claim_count = outcome.loaded.claims
        self.metrics.quarantine_count = len(outcome.report.open)
        key = collected.key
        loaded_at = collected.fetched_at if self.attempt.restoring else datetime.now(UTC)
        register_batch(self.connection, self.attempt, key, loaded_at)
        advance = Advance(self.attempt.run_id, key.batch_id, "snapshot_hash", token, loaded_at)
        revision = advance_checkpoint(
            self.connection, self.attempt.stream, advance, expected_revision=self.revision
        )
        status: Status = "partial" if _incomplete(quality, outcome) else "success"
        return {
            **self._finish(status, revision),
            "archive_run_id": key.run_id,
            "quality": quality.summary(),
            "exchange": outcome.report.summary(outcome.changes),
            "report": str(report_path(self.data_dir, self.source.instance_id, key.run_id)),
        }

    def _finish(
        self, status: Status, revision: int, error: ErrorCode | None = None
    ) -> dict[str, object]:
        return finish(self.connection, self.attempt, self.metrics, status, revision, error)

    def _skip_status(self, collected: Collected, token: str, unplaced: bool) -> Status | None:
        key = collected.key
        if batch_applied(self.connection, self.attempt.stream, key):
            return "skipped"
        if self.checkpoint is None:
            return None
        previous = checkpoint_batch(self.connection, self.attempt, self.checkpoint)
        same = self.checkpoint["cursor_token"] == token and not unplaced
        if same and self._loaded_all(previous) and not self._journaled(collected):
            return "not_modified"
        if self.attempt.mode == "replay" and collected.fetched_at < archive_time(
            self.archive, key, previous
        ):
            return "skipped"
        return None

    def _journaled(self, collected: Collected) -> bool:
        """Whether this import was loaded before, or stopped while it loaded.

        A binding that waited for it can have been the only reason, and the present ledger no longer
        shows that. A rebuild repeats the import, because the identity journal names its captures.
        """
        return loaded_until(Journal(self.data_dir).state(), collected) is not None

    def _loaded_all(self, previous: RowMapping) -> bool:
        """An import that left objects out is loaded again, because a review can settle them."""
        table = state_table(ATTEMPTS)
        key = {**self.attempt.stream.columns(), "run_id": previous["run_id"]}
        query = sa.select(table.c.status).filter_by(**key, attempt=previous["attempt"])
        return self.connection.scalar(query) == "success"


def _incomplete(quality: QualityReport, outcome: Outcome) -> bool:
    report = outcome.report
    return bool(quality.incomplete or report.open or report.unread)
