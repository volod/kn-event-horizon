"""The one rule for a stated partial date: a year, a year and month, or a full calendar date.

The rule is one pattern, so PostgreSQL, JSON Schema, Pydantic and Python give the same answer. It uses
no lookaround, which the regular expressions of Pydantic do not have. Year 0000 does not exist.
"""

import re

_YEAR = "(?:[0-9]{3}[1-9]|[0-9]{2}[1-9]0|[0-9][1-9]00|[1-9]000)"
_EVERY_MONTH = "(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|1[0-9]|2[0-8]))?"
_LONGER_THAN_28 = "(?:0[13-9]|1[0-2])-(?:29|30)"
_LONGER_THAN_30 = "(?:0[13578]|1[02])-31"
# Two digits that 4 divides, without 00: a century is a leap year only when 400 divides it.
_BY_FOUR = "(?:0[48]|[2468][048]|[13579][26])"
_LEAP_DAY = f"(?:[0-9]{{2}}{_BY_FOUR}|{_BY_FOUR}00)-02-29"
PARTIAL_DATE = (
    f"^(?:{_YEAR}(?:-(?:{_EVERY_MONTH}|{_LONGER_THAN_28}|{_LONGER_THAN_30}))?|{_LEAP_DAY})$"
)
_DATE = re.compile(PARTIAL_DATE)


def is_partial_date(text: str) -> bool:
    """True when the text has the shape and names a date that the calendar has."""
    return _DATE.fullmatch(text) is not None
