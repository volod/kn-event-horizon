"""The request pace of one plan or apply: the instance profile's budget and rate limit.

A source run keeps its pace in the evidence database. A plan or an apply is one process, so it keeps
it in memory. A pause that the instance asks for with `Retry-After` holds every later request.
"""

import time
from collections import deque
from collections.abc import Callable, Mapping
from typing import Any

from kn.interchange.inventree.export.errors import ExportError
from kn.interchange.inventree.session import InstanceError

_SPENT = "the instance profile's request budget is spent"


class Pacing:
    """`Usage` for `Connection`: at most `requests` in any `per_seconds`, `max_requests` in all."""

    def __init__(
        self,
        max_requests: int,
        requests: int,
        per_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.max_requests = max_requests
        self.requests = requests
        self.per_seconds = per_seconds
        self.used = 0
        self._clock = clock
        self._recent: deque[float] = deque()
        self._paused_until = 0.0

    def reserve(self) -> float:
        """Reserve one request, or return the seconds until one may be sent."""
        now = self._clock()
        if now < self._paused_until:
            return self._paused_until - now
        while self._recent and self._recent[0] <= now - self.per_seconds:
            self._recent.popleft()
        if len(self._recent) >= self.requests:
            return self._recent[0] + self.per_seconds - now
        if self.used >= self.max_requests:
            raise InstanceError("budget_exhausted", _SPENT)
        self.used += 1
        self._recent.append(now)
        return 0.0

    def received(self, size: int) -> None:
        """The response limit is the connection's; nothing is kept here."""

    def defer(self, seconds: float) -> None:
        self._paused_until = max(self._paused_until, self._clock() + seconds)


def pacing(config: Mapping[str, Any]) -> Pacing:
    """The pace of an instance profile."""
    access = config.get("access")
    access = access if isinstance(access, dict) else {}
    budget = access.get("request_budget")
    limit = access.get("rate_limit")
    found = budget.get("max_requests") if isinstance(budget, dict) else None
    if not isinstance(found, int) or not isinstance(limit, dict):
        raise ExportError("configuration", "the instance profile has no request budget")
    return Pacing(found, int(limit["requests"]), float(limit["per_seconds"]))
