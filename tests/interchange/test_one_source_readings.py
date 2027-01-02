"""An observation holds the reading of one source record, and the export reports the others."""

from collections.abc import Sequence
from itertools import product

import pytest

from kn.identity.model import SourceKey
from kn.interchange.export.declarations import OTHER_READING
from kn.interchange.export.model import ExportLoss, Statement
from kn.interchange.export.observations import collect_observations
from kn.interchange.export.ties import DISPUTED
from tests.every_case import every_case
from tests.interchange.builders import OFFER, PART
from tests.interchange.test_interchange_key_independence import (
    _CLASSES,
    CONTRACT,
    EARLY,
    LATE,
    PRICE,
    _reading,
)
from tests.key_schemes import SCHEMES, keys_from

CLASS = "core.price_observation"
CURRENCY, TAX, TIME = "price.currency", "price.tax_basis", "price.observed_at"
PARAMETER, LIMIT, QUALIFIER = (
    "core.parameter_observation",
    "parameter.raw_value",
    "parameter.qualifier",
)
LATEST = "2026-07-01T00:00:00Z"
CONDITIONS = {"break_qty": 1}

# Two sources state one observation, or two records of one source, under each key scheme.
CASES = tuple(product(SCHEMES, ("sources", "records")))
# The record, the field, its value or none when the record emptied it, and when it was stated.
type Stated = tuple[str, str, str | None, str]
FIRST: list[Stated] = [
    ("a", PRICE, "5.50", EARLY),
    ("a", CURRENCY, "EUR", EARLY),
    ("a", TAX, "net", EARLY),
    ("a", TIME, EARLY, EARLY),
]


def _statements(stated: Sequence[Stated], apart: str) -> list[Statement]:
    found = [
        Statement(
            OFFER,
            CLASS,
            field_id,
            CONDITIONS,
            _reading(f"{name}/{field_id}/{value}/{at}", field_id, value, at),
            SourceKey(source=name if apart == "sources" else "fixture", key=name),
        )
        for name, field_id, value, at in stated
    ]
    return sorted(found, key=lambda item: str((item.reading.provenance or {})["claim_key"]))


@every_case(("scheme", "apart"), CASES)
@pytest.mark.parametrize(
    ("other", "expected", "lost"),
    [
        pytest.param(
            [("b", PRICE, "3.30", LATE), ("b", CURRENCY, "USD", LATE)],
            {PRICE: "3.30", CURRENCY: "USD"},
            (CURRENCY, TAX, PRICE),
            id="newer-reading",
        ),
        pytest.param(
            [
                ("b", PRICE, "3.30", LATE),
                ("b", CURRENCY, "USD", LATE),
                ("a", PRICE, "5.60", LATEST),
            ],
            {PRICE: "5.60", CURRENCY: "EUR", TAX: "net", TIME: EARLY},
            (CURRENCY, PRICE),
            id="first-reading-changes-again",
        ),
        pytest.param(
            [("b", PRICE, "3.30", LATE), ("b", TAX, None, LATEST)],
            {PRICE: "3.30", TAX: None},
            (CURRENCY, TAX, PRICE),
            id="newer-reading-without-a-detail",
        ),
        pytest.param(
            [("b", PRICE, "5.50", LATE), ("b", TIME, LATE, LATE)],
            {PRICE: "5.50", TIME: LATE},
            (CURRENCY, TAX),
            id="equal-price-with-less-detail",
        ),
        pytest.param(
            [*(("b", field_id, value, LATE) for _, field_id, value, _ in FIRST[:3])],
            {PRICE: "5.50", CURRENCY: "EUR", TAX: "net"},
            (),
            id="equal-reading",
        ),
    ],
)
def test_no_field_of_another_record_joins_a_reading(
    scheme: str,
    apart: str,
    other: list[Stated],
    expected: dict[str, str | None],
    lost: tuple[str, ...],
) -> None:
    with keys_from(scheme):
        (record,), _, omissions = collect_observations(
            _statements([*FIRST, *other], apart), _CLASSES, CONTRACT
        )
    assert {item.field_id: item.value for item in record.readings} == expected
    assert list(omissions) == [ExportLoss(OTHER_READING, CLASS, OFFER, key) for key in lost]


@every_case("scheme", SCHEMES)
@pytest.mark.parametrize(
    ("apart", "expected", "lost"),
    [
        (
            "sources",
            {PRICE: "5.50", CURRENCY: "EUR", TAX: "net", TIME: EARLY},
            (CURRENCY,),
        ),
        ("records", {PRICE: None, CURRENCY: "USD"}, (CURRENCY, TAX, PRICE)),
    ],
)
def test_a_reading_without_its_value_speaks_only_for_its_source(
    scheme: str, apart: str, expected: dict[str, str | None], lost: tuple[str, ...]
) -> None:
    """The price of the other source stands. An older record of the same source does not return."""
    other: list[Stated] = [("b", PRICE, None, LATE), ("b", CURRENCY, "USD", LATE)]
    with keys_from(scheme):
        (record,), _, omissions = collect_observations(
            _statements([*FIRST, *other], apart), _CLASSES, CONTRACT
        )
    assert {item.field_id: item.value for item in record.readings} == expected
    assert list(omissions) == [ExportLoss(OTHER_READING, CLASS, OFFER, key) for key in lost]


@every_case("scheme", SCHEMES)
@pytest.mark.parametrize(
    ("details_of", "expected", "lost"),
    [
        ("parameter:7", {LIMIT: "5.5", QUALIFIER: "max"}, ()),
        ("parameter:8", {QUALIFIER: "max"}, (LIMIT,)),
    ],
    ids=["same-object", "other-object"],
)
def test_an_object_and_its_metadata_state_one_reading(
    scheme: str, details_of: str, expected: dict[str, str], lost: tuple[str, ...]
) -> None:
    """An InvenTree import reads the metadata of an object at another time, as a record of its own."""
    stated = [
        ("parameter:7", LIMIT, "5.5", EARLY),
        (f"{details_of}/metadata", QUALIFIER, "max", LATE),
    ]
    with keys_from(scheme):
        (record,), _, omissions = collect_observations(
            [
                Statement(
                    PART,
                    PARAMETER,
                    field_id,
                    {"parameter": "Supply voltage"},
                    _reading(f"{key}/{field_id}", field_id, value, at),
                    SourceKey(source="microelectronics:main", key=key),
                )
                for key, field_id, value, at in stated
            ],
            _CLASSES,
            CONTRACT,
        )
    assert {item.field_id: item.value for item in record.readings} == expected
    assert list(omissions) == [ExportLoss(OTHER_READING, PARAMETER, PART, key) for key in lost]


@every_case(("scheme", "apart"), CASES)
def test_two_records_of_one_time_that_disagree_are_a_conflict(scheme: str, apart: str) -> None:
    other: list[Stated] = [("b", PRICE, "3.30", EARLY)]
    with keys_from(scheme):
        found, _, omissions = collect_observations(
            _statements([*FIRST, *other], apart), _CLASSES, CONTRACT
        )
    assert (found, omissions) == ((), (ExportLoss(DISPUTED, CLASS, OFFER, PRICE),))
