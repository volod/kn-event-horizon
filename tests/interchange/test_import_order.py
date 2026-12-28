"""A first import orders the statements of one package by what they state."""

from typing import Any

import pytest

from kn.evidence.values import DateValue, Missing, NumberValue
from kn.identity.profiles import load_profiles
from kn.interchange.errors import InterchangeError
from kn.interchange.import_load import plan_import
from kn.interchange.import_read import open_package
from kn.quality.project_root import discover_project_root
from tests.interchange.sealing import seal_package
from tests.interchange.test_interchange_key_independence import (
    AS_OF,
    CONTRACT,
    LATE,
    NOT_APPLICABLE,
    NOT_FOUND,
    _stock,
)
from tests.key_schemes import SCHEMES, keys_from
from tests.sample_keys import archive_id


def _loaded(records: list[dict[str, Any]]) -> list[tuple[object, str]]:
    """What a first load states and cites, in the order in which it journals the versions."""
    payload = seal_package(records, CONTRACT, producer="other", as_of=AS_OF)
    planned = plan_import(
        open_package(payload, CONTRACT),
        CONTRACT,
        load_profiles(discover_project_root()),
        package_producer="other",
        same_producer=False,
        record_id=archive_id("record"),
        fetch_id=archive_id("fetch"),
        inactive=frozenset(),
        known=lambda *_: True,
        waits=lambda *_: False,
    )
    return [
        (_shown(row.delivery.statements[0].value), row.delivery.origin_uri[-1])
        for _, group in planned.others
        for row in group
    ]


def _shown(value: Any) -> object:
    if isinstance(value, NumberValue):
        return int(value.number)
    if isinstance(value, DateValue):
        return str(value.date)
    return value.reason if isinstance(value, Missing) else value


@pytest.mark.parametrize("scheme", SCHEMES)
def test_a_first_load_orders_fetches_of_one_time_by_what_they_state(scheme: str) -> None:
    def values(*records: dict[str, Any]) -> list[object]:
        return [value for value, _ in _loaded(list(records))]

    def expected(name: str, value: object) -> dict[str, Any]:
        return _stock(name, value, field_id="stock.expected_on")

    zero = "https://example.invalid/0"
    with keys_from(scheme):
        assert values(_stock("a", 40), _stock("b", None)) == [None, 40]
        assert values(_stock("a", 40, LATE), _stock("b", 50), _stock("c", None)) == [None, 50, 40]
        # The text of a date sorts before that of a missing reason, so only the strength decides.
        assert values(
            expected("a", "2026-02-01"), expected("b", NOT_FOUND), expected("c", None)
        ) == [None, "not_found", "2026-02-01"]
        # A value decides, so the missing reasons beside it need no order.
        assert values(_stock("a", NOT_FOUND), _stock("b", NOT_APPLICABLE), _stock("c", 40)) == [
            "not_applicable",
            "not_found",
            40,
        ]
        equal = [_stock("a", 40), _stock("b", 40, origin=zero)]
        assert _loaded(equal) == [(40, "0"), (40, "1")]


def test_two_values_of_one_fetch_time_are_refused_by_the_import() -> None:
    records = [_stock("a", 40), _stock("b", 50)]
    with pytest.raises(InterchangeError) as refused:
        open_package(seal_package(records, CONTRACT, producer="other", as_of=AS_OF), CONTRACT)
    assert refused.value.rule == "conflict"
