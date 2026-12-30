"""The one rule for a stated timestamp. Every input that accepts one checks it here."""

import re
from datetime import UTC, datetime

# PostgreSQL, Avro timestamp-micros, Pydantic and Python keep microseconds. Each of them drops or
# rounds finer digits without an error, so the text is refused before it is read.
FRACTION_DIGITS = 6
# RFC 3339 text, the form of a timestamp in every contract.
TIMESTAMP_PATTERN = (
    r"^[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt][0-9]{2}:[0-9]{2}:[0-9]{2}"
    rf"(?:\.[0-9]{{1,{FRACTION_DIGITS}}})?(?:[Zz]|[+-][0-9]{{2}}:[0-5][0-9])$"
)
_TIMESTAMP = re.compile(TIMESTAMP_PATTERN)
_FINER = re.compile(rf"[.,][0-9]{{{FRACTION_DIGITS + 1}}}")
# `datetime.fromisoformat` reads the offset +01:60 as +02:00.
_LONG_OFFSET = re.compile(r"[+-][0-9]{2}:?[6-9][0-9](?::?[0-9]{2}(?:[.,][0-9]+)?)?$")


def read(text: str) -> datetime:
    """A time in any ISO 8601 form that Python reads, as a source may write it.

    A digit below a microsecond and an offset of 60 minutes or more are refused, never changed. The
    result can lack an offset; `utc` and `stated` refuse that.
    """
    if _FINER.search(text):
        raise ValueError(f"use at most {FRACTION_DIGITS} fraction digits in a timestamp")
    if _LONG_OFFSET.search(text):
        raise ValueError("use at most 59 minutes in a UTC offset")
    return datetime.fromisoformat(text.upper())


def rfc3339(text: str) -> datetime:
    """A time in the form of `TIMESTAMP_PATTERN`, with the offset that its source states."""
    if _TIMESTAMP.fullmatch(text) is None:
        raise ValueError(
            "use an exact timestamp with an explicit UTC offset and at most "
            f"{FRACTION_DIGITS} fraction digits"
        )
    return read(text)


def utc(value: object) -> datetime:
    """Require an actual instant; never infer midnight, a timezone or epoch seconds."""
    if isinstance(value, str):
        value = rfc3339(value)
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
