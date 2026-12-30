"""The times that an instance states: local text to the minute, without an offset.

InvenTree shows a stored UTC time in the time zone of its server and names that zone nowhere in the
API, so the reviewed instance profile states it. When the clock goes back, one hour of local times
occurs twice, and the text does not say which one it means. Such a time is unclear unless the answer
came before the second hour. KN reports an unclear time and never guesses it.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from kn.instants import read, utc

# How far the clocks of KN and of the instance can differ.
CLOCK_SKEW = timedelta(minutes=5)


class UnclearTime(ValueError):
    """A local time that occurred twice."""


@dataclass(frozen=True, slots=True)
class Clock:
    """Reads the times of one answer: the zone of its server, and when KN got it."""

    zone: ZoneInfo
    fetched_at: datetime

    def exact(self, value: object) -> datetime:
        """The UTC time. `UnclearTime` or another `ValueError` when the value does not give one."""
        if not isinstance(value, str) or not value.strip():
            raise ValueError("timestamp")
        parsed = read(value.strip())
        if parsed.tzinfo is not None:
            return utc(parsed)
        first, second = (utc(parsed.replace(tzinfo=self.zone, fold=fold)) for fold in (0, 1))
        if parsed not in {
            item.astimezone(self.zone).replace(tzinfo=None) for item in (first, second)
        }:
            raise ValueError("the zone skips this local time")
        if first == second or second > self.fetched_at + CLOCK_SKEW:
            return first
        raise UnclearTime("the clock of the instance showed this local time twice")

    def time(self, value: object) -> datetime | None:
        """The UTC time, or None when the value is empty, unreadable or unclear."""
        try:
            return self.exact(value)
        except ValueError:
            return None
