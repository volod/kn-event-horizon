"""Timestamps at the ends of the calendar. Only their UTC value decides whether they fit."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from kn.interchange.inventree.imports.times import Clock

# Each is a valid local time whose UTC value is an hour outside the calendar.
OUTSIDE = ("0001-01-01T00:00:00+01:00", "9999-12-31T23:59:59-01:00")
# Each is the first or the last representable UTC instant, in UTC and with an offset.
LIMITS = (
    "0001-01-01T00:00:00Z",
    "0001-01-01T01:00:00+01:00",
    "9999-12-31T23:59:59.999999Z",
    "9999-12-31T22:59:59.999999-01:00",
)

# Reads what a scripted InvenTree in UTC answered late in 2026.
UTC_CLOCK = Clock(ZoneInfo("UTC"), datetime(2026, 12, 17, 20, tzinfo=UTC))
