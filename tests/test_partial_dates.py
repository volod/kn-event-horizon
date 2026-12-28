"""An impossible calendar date is refused wherever a date value enters KN."""

import pytest
from pydantic import TypeAdapter, ValidationError

from kn.engine.mapping.values import typed_value
from kn.evidence.values import DateValue
from kn.partial_dates import is_partial_date
from kn.supply.rows import PartialDate

POSSIBLE = ("2026", "2026-02", "2024-02-29", "0001-01-01", "9999-12-31")
IMPOSSIBLE = (
    "2026-13",
    "2026-00",
    "2026-02-31",
    "2025-02-29",
    "2026-01-00",
    "0000",
    "2026-1",
    "2026-01-01\n",
)


@pytest.mark.parametrize("text", POSSIBLE)
def test_a_possible_date_is_kept_as_stated(text: str) -> None:
    assert is_partial_date(text)
    assert DateValue(date=text).date == text
    assert TypeAdapter(PartialDate).validate_python(text) == text


@pytest.mark.parametrize("text", IMPOSSIBLE)
def test_an_impossible_date_is_refused(text: str) -> None:
    assert not is_partial_date(text)
    with pytest.raises(ValidationError):
        DateValue(date=text)
    with pytest.raises(ValidationError):
        TypeAdapter(PartialDate).validate_python(text)


def test_a_source_record_with_an_impossible_date_is_an_invalid_value() -> None:
    with pytest.raises(ValueError, match=r"^value_invalid$"):
        typed_value("date", "2026-02-31", language="en")
