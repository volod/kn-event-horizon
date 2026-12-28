"""An import versions a field by its validity interval."""

from typing import Any

import pytest

from kn.interchange.field_values import field_statement
from kn.interchange.import_values import field_version
from tests.interchange.builders import FETCHED
from tests.interchange.test_field_validity import KINDS, SPEC, STATED, _limited
from tests.interchange.test_interchange_key_independence import (
    AS_OF,
    EARLY,
    LATE,
    _stock,
)

VERSION_WITHOUT_INTERVAL = "d10a4af34bc1ca6dfa64401ac2883f7d3b1a1fb18794e08374c5c7fa24ef11b8"


def _version(record: dict[str, Any]) -> str:
    (field,) = record["fields"]
    statement = field_statement(field, SPEC)
    assert statement is not None
    return field_version(statement, field["provenance"])


@pytest.mark.parametrize("value", STATED, ids=KINDS)
def test_each_interval_is_a_version_of_its_own(value: object) -> None:
    intervals = [(EARLY, LATE), (EARLY, None), (None, LATE), (EARLY, AS_OF), (FETCHED, LATE)]
    versions = {_version(_limited(value, *item)) for item in intervals}
    assert len(versions | {_version(_stock("a", value))}) == len(intervals) + 1


def test_a_field_without_an_interval_keeps_its_version() -> None:
    """The digest is the one that imports journaled before the interval was read."""
    field = _stock("a", 40)["fields"][0]
    field["provenance"] |= {"claim_key": "claim", "record_version": "1"}
    statement = field_statement(field, SPEC)
    assert statement is not None
    assert field_version(statement, field["provenance"]) == VERSION_WITHOUT_INTERVAL


def test_two_texts_of_one_instant_are_one_version() -> None:
    texts = [EARLY, "2026-01-15T00:00:00.000Z", "2026-01-15T02:00:00+02:00"]
    assert len({_version(_limited(40, text, None)) for text in texts}) == 1
