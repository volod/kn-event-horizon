"""The one rule for a stated partial date: a year, a year and month, or a full calendar date."""

import re
from datetime import date

from kn.contracts.sqlalchemy import PARTIAL_DATE

_SHAPE = re.compile(PARTIAL_DATE)
_FIRST = 1


def is_partial_date(text: str) -> bool:
    """True when the text has the shape and names a date that the calendar has."""
    if _SHAPE.fullmatch(text) is None:
        return False
    year, month, day = (*(int(part) for part in text.split("-")), _FIRST, _FIRST)[:3]
    try:
        date(year, month, day)
    except ValueError:
        return False
    return True


def partial_date(text: str) -> str:
    """Keep a stated date unchanged, or refuse it."""
    if not is_partial_date(text):
        raise ValueError("use a year, a year and month, or a full date that the calendar has")
    return text
