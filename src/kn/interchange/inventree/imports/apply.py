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
from kn.engine.outcomes import CONTENT_PURGED, ErrorCode, Metrics, RunFailure, Status
from kn.engine.quality.report import QualityReport
from kn.engine.replay_order import Journaled
from kn.engine.retained import check_retained_source, purged_report
from kn.engine.snapshot_state import (
    batch_applied,
    checkpoint_batch,
    note_unchanged,
    register_batch,
    replays_older,
)
from kn.engine.state import ATTEMPTS, state_table
from kn.identity.journal import Journal
from kn.identity.store import lock as identity_lock
from kn.interchange.inventree.crosswalks import load_crosswalks
from kn.interchange.inventree.imports import ledger
from kn.interchange.inventree.imports.batch import Collected
from kn.interchange.inventree.imports.fingerprint import (
    content_token,
    cursor_records,
    record_digests,
)
from kn.interchange.inventree.imports.load import (
    Import,
    Outcome,
    load_import,
    loaded_until,
    unchanged,
)
from kn.interchange.inventree.imports.recapture import Recapture, recapture
from kn.interchange.inventree.imports.repeated import recorded_repeats, repeats, state_again
from kn.interchange.inventree.imports.report import (
    ImportReport,
    Previous,
    read_previous,
    report_path,
)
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
    # `renewing` when a sweep loads this import, because it holds what a withdrawn one stated.
    journaled: Journaled = None

    @property
    def revision(self) -> int:
        return INITIAL_REVISION if self.checkpoint is None else int(self.checkpoint["revision"])

    def load(self, collected: Collected, contracts: tuple[Contract, ...]) -> dict[str, object]:
        connection = self.connection
        transaction = connection.begin_nested if self.attempt.restoring else connection.begin
        try:
            with transaction():
                identity_lock(connection)
                if not self.attempt.restoring:
                    check_retained_source(self.archive, self.attempt.stream.source_id)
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
        item = Import(
            self.connection, self.root, self.data_dir, self.source, collected, load(self.root)
        )
        current = ledger.view(self.data_dir, self.source.instance_id)
        last = self._last_batch()
        previous = None if last is None else read_previous(self._report(last))
        digests = record_digests(collected, {} if previous is None else previous.records)
        crosswalks = load_crosswalks(self.root, self.source.instance_id)
        token = content_token(collected, current, crosswalks, digests)
        if batch_applied(self.connection, self.attempt.stream, collected.key):
            return self._finish("skipped", self.revision)
        if self.attempt.restoring and (
            again := recorded_repeats(Journal(self.data_dir).state(), collected)
        ):
            state_again(item, self.archive, contracts, repeats(item, again), restoring=True)
            return self._repeat(last, previous, None)
        if self.attempt.restoring and self.journaled is None and not self._was_loaded(item):
            # The database never loaded it. A rebuild repeats the history and adds nothing.
            return self._repeat(last, previous, None)
        if last is not None and (not self.attempt.restoring or self.journaled == "first"):
            ended = self._without_load(item, last, previous, current, token)
            if ended is not None:
                return ended
        quality = QualityReport(records=sum(map(len, collected.items.values())))
        quality.assess(self.source.quality, complete=self.source.overlap is None)
        records = cursor_records(collected, digests)
        outcome = load_import(
            item,
            self.archive,
            contracts,
            records,
            restoring=self.attempt.restoring,
            journaled=self.journaled,
        )
        if self._recapture().withheld:
            quality.note(CONTENT_PURGED)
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

    def _without_load(
        self,
        item: Import,
        last: RowMapping,
        previous: Previous | None,
        current: ledger.LedgerView,
        token: str,
    ) -> dict[str, object] | None:
        """The result of an import that says nothing new or is older than the last one."""
        assert self.checkpoint is not None
        collected = item.collected
        # A bound object that is gone is always news: its binding ends, so no later import asks for it.
        repeated = (
            self.checkpoint["cursor_token"] == token
            and not collected.missing
            and not self._journaled(collected)
        )
        if repeated and previous is not None and not current.unplaced:
            report = unchanged(item, previous, self._recapture().needed)
            if report is not None:
                note_unchanged(self.archive, self.attempt, last, collected.fetched_at)
                return self._repeat(last, previous, report)
        if replays_older(self.archive, self.attempt, collected.key, collected.fetched_at, last):
            return self._finish("skipped", self.revision)
        return None

    def _last_batch(self) -> RowMapping | None:
        """The batch of the last import that was loaded."""
        if self.checkpoint is None:
            return None
        return checkpoint_batch(self.connection, self.attempt, self.checkpoint)

    def _report(self, batch: RowMapping) -> Path:
        return report_path(self.data_dir, self.source.instance_id, batch["archive_run_id"])

    def _repeat(
        self, last: RowMapping | None, previous: Previous | None, report: ImportReport | None
    ) -> dict[str, object]:
        """Load nothing. What the last import left out still needs attention."""
        withheld = self._recapture().withheld
        if not withheld and (last is None or self._loaded_all(last)):
            return self._finish("not_modified", self.revision)
        self.metrics.quarantine_count = 0 if previous is None else previous.open
        result = self._finish("partial", self.revision)
        if withheld:
            result["quality"] = purged_report().summary()
        if last is None or report is None or previous is None:
            return result
        return {
            **result,
            "archive_run_id": last["archive_run_id"],
            "exchange": {
                **report.summary(ledger.Changes()),
                "duplicates": list(previous.duplicates),
                "loaded": {},
            },
            "report": str(self._report(last)),
        }

    def _recapture(self) -> Recapture:
        state = Journal(self.data_dir).state()
        return recapture(self.connection, self.archive, state, self.attempt.stream.source_id)

    def _was_loaded(self, item: Import) -> bool:
        """Whether a run loaded this import. It can have loaded nothing that the journal names."""
        if self._journaled(item.collected) or item.report_path.is_file():
            return True
        # An interrupted load can have journaled matches only, which name their capture.
        read = {capture.record_id for capture in item.collected.responses}
        return any(event.evidence in read for event in Journal(self.data_dir).state().events)

    def _journaled(self, collected: Collected) -> bool:
        """Whether this import was loaded before, or stopped while it loaded.

        A binding that waited for it can have been the only reason, and the present ledger no longer
        shows that.
        """
        return loaded_until(Journal(self.data_dir).state(), collected) is not None

    def _loaded_all(self, previous: RowMapping) -> bool:
        """Whether the last import left nothing out."""
        table = state_table(ATTEMPTS)
        key = {**self.attempt.stream.columns(), "run_id": previous["run_id"]}
        query = sa.select(table.c.status).filter_by(**key, attempt=previous["attempt"])
        return self.connection.scalar(query) == "success"


def _incomplete(quality: QualityReport, outcome: Outcome) -> bool:
    return quality.incomplete or outcome.report.incomplete
