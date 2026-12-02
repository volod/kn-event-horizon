"""HTTP statuses and bounded retry delays."""

import random
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

from kn.engine.outcomes import RunFailure

REDIRECTS = frozenset({301, 302, 303, 307, 308})
TRANSIENT = frozenset({408, 500, 502, 503, 504})
_RETRY_FLOOR = 0.25
_MAX_JITTER_STEP = 5
_MAX_RETRY_AFTER = int(
    (datetime.max.replace(tzinfo=UTC) - datetime.min.replace(tzinfo=UTC)).total_seconds()
)


def backoff(index: int) -> float:
    minimum = _RETRY_FLOOR * 2 ** min(index, _MAX_JITTER_STEP)
    return random.uniform(minimum, minimum * 2)


def retry_after(value: str) -> float | None:
    value = value.strip()
    if value.isascii() and value.isdecimal():
        digits = value.lstrip("0")
        return (
            float(min(int(digits or "0"), _MAX_RETRY_AFTER))
            if len(digits) <= 12
            else float(_MAX_RETRY_AFTER)
        )
    try:
        instant = parsedate_to_datetime(value)
        return (
            max(0.0, (instant.astimezone(UTC) - datetime.now(UTC)).total_seconds())
            if instant.tzinfo
            else None
        )
    except (ValueError, OverflowError):
        return None


def response_failure(status: int) -> RunFailure:
    match status:
        case 401:
            return RunFailure("auth_failed", "blocked")
        case 403:
            return RunFailure("permission_denied", "blocked")
        case 429:
            return RunFailure("rate_limited", "blocked")
        case _ if status in TRANSIENT:
            return RunFailure("transient_network")
        case _:
            return RunFailure("payload_invalid")
