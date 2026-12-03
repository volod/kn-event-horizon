"""Durable sampling allowance, independent of ingestion database rebuilds."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from kn.engine.outcomes import RunFailure
from kn.sources.config.schema import CrawlerConfigError


@dataclass(frozen=True, slots=True)
class SamplingDecision:
    key: str
    scope_digest: str
    expires_at: datetime
    max_requests: int
    max_bytes: int

    def check_expiry(self) -> None:
        if datetime.now(UTC) >= self.expires_at:
            raise CrawlerConfigError(
                ("approval", "sampling", "expires_at"),
                "samplingExpired",
                "obtain a current sampling decision",
            )


@dataclass(frozen=True, slots=True)
class SamplingLedger:
    path: Path
    decision: SamplingDecision

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                db.execute(
                    "CREATE TABLE IF NOT EXISTS sampling ("
                    "decision TEXT PRIMARY KEY, scope TEXT NOT NULL, "
                    "requests INTEGER NOT NULL, bytes INTEGER NOT NULL)"
                )
                yield db
        except (sqlite3.Error, OSError):
            raise RunFailure("integrity_lost", "blocked") from None

    def _remaining(self, db: sqlite3.Connection) -> tuple[int, int]:
        decision = self.decision
        decision.check_expiry()
        row = db.execute(
            "SELECT scope, requests, bytes FROM sampling WHERE decision = ?", (decision.key,)
        ).fetchone()
        if row is None:
            return decision.max_requests, decision.max_bytes
        scope, requests, available = row
        if scope != decision.scope_digest:
            raise CrawlerConfigError(
                ("approval", "sampling"),
                "samplingDecisionChanged",
                "obtain a new decision reference for changed sampling controls",
            )
        if requests <= 0 or available <= 0:
            raise RunFailure("budget_exhausted", "blocked")
        return int(requests), int(available)

    def check(self) -> None:
        with self._transaction() as db:
            self._remaining(db)

    def reserve(self, limit: int) -> int:
        """Charge the request and its full body allowance before opening the exchange."""
        with self._transaction() as db:
            requests, available = self._remaining(db)
            allowance = min(available, limit)
            db.execute(
                "INSERT INTO sampling VALUES (?, ?, ?, ?) ON CONFLICT(decision) "
                "DO UPDATE SET requests = excluded.requests, bytes = excluded.bytes",
                (
                    self.decision.key,
                    self.decision.scope_digest,
                    requests - 1,
                    available - allowance,
                ),
            )
        return allowance

    def release(self, unused: int) -> None:
        with self._transaction() as db:
            db.execute(
                "UPDATE sampling SET bytes = bytes + ? WHERE decision = ?",
                (unused, self.decision.key),
            )
