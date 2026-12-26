"""The one rule for a stated timestamp. Every input that accepts one checks it here."""

import re
from datetime import UTC, datetime


def utc(value: object) -> datetime:
    """Require an actual instant; never infer midnight, a timezone or epoch seconds."""
    if isinstance(value, str) and re.match(r"^\d{4}-\d{2}-\d{2}T", value):
        value = datetime.fromisoformat(value)
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("use an exact timestamp with an explicit UTC offset")
    try:
        return value.astimezone(UTC)
    except OverflowError:
        raise ValueError("the UTC value of this timestamp is outside the calendar") from None


def stated(value: datetime) -> datetime:
    """Apply the rule of `utc` and keep the timestamp with the offset that its source states."""
    utc(value)
    return value
