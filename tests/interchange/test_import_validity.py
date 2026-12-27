"""A field keeps the validity interval that its package states."""

from datetime import UTC, datetime
from typing import Any

import pytest

from kn.evidence.records import Time
from kn.interchange.errors import InterchangeError
from kn.interchange.export.query import _validity
from kn.interchange.export.render import _stated
from kn.interchange.import_order import refuse_ties
from kn.interchange.import_read import open_package, seal_package
from kn.interchange.import_values import field_statement, field_version
from tests.interchange.builders import FETCHED
from tests.interchange.test_interchange_key_independence import (
    AS_OF,
    CONTRACT,
    EARLY,
    LATE,
    NOT_FOUND,
    STOCK,
    _reading,
    _stock,
)

START, END = datetime(2026, 1, 15, tzinfo=UTC), datetime(2026, 6, 1, tzinfo=UTC)
SPEC = CONTRACT.fields_by_id[STOCK]
STATED = [40, NOT_FOUND, None]
KINDS = ["value", "missing", "emptied"]
VERSION_WITHOUT_INTERVAL = "d10a4af34bc1ca6dfa64401ac2883f7d3b1a1fb18794e08374c5c7fa24ef11b8"


def _limited(value: object, start: str | None, end: str | None, name: str = "a") -> dict[str, Any]:
    record = _stock(name, value)
    record["fields"][0]["validity"] = {"valid_from": start, "valid_to": end}
    return record


def _version(record: dict[str, Any]) -> str:
    (field,) = record["fields"]
    statement = field_statement(field, SPEC)
    assert statement is not None
    return field_version(statement, field["provenance"])


@pytest.mark.parametrize("value", STATED, ids=KINDS)
@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [(EARLY, LATE, (START, END)), (EARLY, None, (START, None)), (None, LATE, (None, END))],
)
def test_a_statement_has_the_interval_of_its_field(
    value: object, start: str | None, end: str | None, expected: tuple[datetime | None, ...]
) -> None:
    statement = field_statement(_limited(value, start, end)["fields"][0], SPEC)
    assert statement is not None
    times = (statement.valid_from, statement.valid_to)
    assert tuple(None if item is None else item.at for item in times) == expected
    assert {item.precision for item in times if item is not None} == {"second"}


def test_a_field_without_an_interval_states_none_and_keeps_its_version() -> None:
    """The digest is the one that imports journaled before the interval was read."""
    field = _stock("a", 40)["fields"][0]
    field["provenance"] |= {"claim_key": "claim", "record_version": "1"}
    statement = field_statement(field, SPEC)
    assert statement is not None
    assert (statement.valid_from, statement.valid_to) == (None, None)
    assert field_version(statement, field["provenance"]) == VERSION_WITHOUT_INTERVAL


@pytest.mark.parametrize("value", STATED, ids=KINDS)
def test_each_interval_is_a_version_of_its_own(value: object) -> None:
    intervals = [(EARLY, LATE), (EARLY, None), (None, LATE), (EARLY, AS_OF), (FETCHED, LATE)]
    versions = {_version(_limited(value, *item)) for item in intervals}
    assert len(versions | {_version(_stock("a", value))}) == len(intervals) + 1


def test_two_texts_of_one_instant_are_one_interval() -> None:
    texts = [EARLY, "2026-01-15T00:00:00.000Z", "2026-01-15T02:00:00+02:00"]
    records = [_limited(40, text, None, str(number)) for number, text in enumerate(texts)]
    refuse_ties(records, CONTRACT)
    statements = [field_statement(item["fields"][0], SPEC) for item in records]
    assert len({item.digest for item in statements if item is not None}) == 1
    assert len({_version(_limited(40, text, None)) for text in texts}) == 1
    fraction = field_statement(_limited(40, "2026-01-15T00:00:00.500Z", None)["fields"][0], SPEC)
    assert fraction is not None
    assert fraction.valid_from == Time(at=START.replace(microsecond=500_000), precision="subsecond")


@pytest.mark.parametrize("value", STATED[:2], ids=KINDS[:2])
@pytest.mark.parametrize("other", [(EARLY, None), (None, LATE), None])
def test_one_value_with_two_intervals_at_one_fetch_time_is_refused(
    value: object, other: tuple[str | None, str | None] | None
) -> None:
    first = _limited(value, EARLY, LATE)
    second = _stock("b", value) if other is None else _limited(value, *other, "b")
    with pytest.raises(InterchangeError) as refused:
        open_package(seal_package([first, second], CONTRACT, producer="p", as_of=AS_OF), CONTRACT)
    assert refused.value.rule == "conflict"
    refuse_ties([first, _limited(value, EARLY, LATE, "b")], CONTRACT)


@pytest.mark.parametrize(("start", "end"), [(None, None), (LATE, EARLY), (EARLY, EARLY)])
def test_a_package_with_an_empty_interval_is_refused(start: str | None, end: str | None) -> None:
    payload = seal_package([_limited(40, start, end)], CONTRACT, producer="p", as_of=AS_OF)
    with pytest.raises(InterchangeError):
        open_package(payload, CONTRACT)


@pytest.mark.parametrize("start", [START, None])
@pytest.mark.parametrize("value", STATED, ids=KINDS)
def test_an_export_states_an_open_end_as_null(value: object, start: datetime | None) -> None:
    end = None if start else END
    interval = _validity({"valid_from": start, "valid_to": end})
    field = _stated(_reading("a", STOCK, value, LATE, **interval), SPEC)
    assert field is not None
    assert field["validity"] == {
        "valid_from": EARLY if start else None,
        "valid_to": LATE if end else None,
    }
