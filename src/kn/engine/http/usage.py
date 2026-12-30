"""Commit request reservations and measured bytes before loading a snapshot."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.engine.attempts import Attempt
from kn.engine.http.policy import HttpPolicy
from kn.engine.outcomes import Metrics, RunFailure
from kn.engine.sampling import SamplingLedger
from kn.engine.state import ATTEMPTS, HTTP_REQUESTS, state_table

_BIGINT_MAX = (1 << 63) - 1


def _now(connection: Connection) -> datetime:
    value = connection.scalar(sa.func.clock_timestamp())
    assert isinstance(value, datetime)
    return value


def _after(value: datetime, seconds: int | float) -> datetime:
    try:
        return value + timedelta(seconds=seconds)
    except OverflowError:
        return datetime.max.replace(tzinfo=UTC)


@dataclass(slots=True)
class RequestUsage:
    connection: Connection
    attempt: Attempt
    policy: HttpPolicy
    metrics: Metrics
    sampling: SamplingLedger | None = None

    @contextmanager
    def body_allowance(self, limit: int) -> Iterator[int | None]:
        if self.sampling is None:
            yield None
            return
        allowance = self.sampling.reserve(limit)
        before = self.metrics.bytes_received
        try:
            yield allowance
        finally:
            unused = allowance - (self.metrics.bytes_received - before)
            if unused:
                self.sampling.release(unused)

    def reserve(self) -> float:
        """Reserve one GET or return the seconds until the source can issue another."""
        if self.sampling is not None:
            self.sampling.check()
        with self.connection.begin():
            lock_key = f"kn.http.requests:{self.attempt.stream.source_id}".encode("ascii")
            lock = int.from_bytes(sha256(lock_key).digest()[:8], signed=True)
            self.connection.execute(sa.select(sa.func.pg_advisory_xact_lock(lock)))
            self._check_budget()
            now = _now(self.connection)
            available = self._available_at(now)
            if available > now:
                return (available - now).total_seconds()
            next_request = self.metrics.requests_used + 1
            self.connection.execute(
                state_table(HTTP_REQUESTS)
                .insert()
                .values(**self.attempt.key(), request_no=next_request, reserved_at=now)
            )
            self._update_attempt(requests_used=next_request)
        self.metrics.requests_used = next_request
        return 0.0

    def received(self, size: int) -> None:
        total = self.metrics.bytes_received + size
        self.metrics.bytes_received = total
        with self.connection.begin():
            self._update_attempt(bytes_received=total)

    def defer(self, seconds: float) -> None:
        with self.connection.begin():
            table = state_table(HTTP_REQUESTS)
            key = {**self.attempt.key(), "request_no": self.metrics.requests_used}
            self.connection.execute(
                table.update()
                .where(*(table.c[name] == value for name, value in key.items()))
                .values(retry_until=_after(_now(self.connection), seconds))
            )

    def remaining(self) -> int:
        """The requests that the budget of this run still allows, over all of its attempts."""
        with self.connection.begin():
            return self._remaining()

    def _check_budget(self) -> None:
        if self._remaining() <= 0:
            raise RunFailure("budget_exhausted", "blocked")

    def _remaining(self) -> int:
        table = state_table(ATTEMPTS)
        key = {**self.attempt.stream.columns(), "run_id": self.attempt.run_id}
        prior = self.connection.scalar(
            sa.select(sa.func.sum(table.c.requests_used)).filter_by(**key)
        )
        return self.attempt.request_budget - int(prior or 0)

    def _available_at(self, now: datetime) -> datetime:
        table = state_table(HTTP_REQUESTS)
        source = table.c.source_id == self.attempt.stream.source_id
        cooldown = self.connection.scalar(
            sa.select(sa.func.max(table.c.retry_until)).where(source, table.c.retry_until > now)
        )
        if self.policy.rate_requests > _BIGINT_MAX:
            return cooldown or now
        oldest = self.connection.scalar(
            sa.select(table.c.reserved_at)
            .where(source)
            .order_by(table.c.reserved_at.desc())
            .offset(self.policy.rate_requests - 1)
            .limit(1)
        )
        return max(cooldown or now, _after(oldest, self.policy.rate_seconds) if oldest else now)

    def _update_attempt(self, **values: int) -> None:
        table = state_table(ATTEMPTS)
        self.connection.execute(
            table.update()
            .where(*(table.c[name] == value for name, value in self.attempt.key().items()))
            .values(**values)
        )
