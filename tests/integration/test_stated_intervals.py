"""A claim of an ordinary source has the validity interval that its record states."""

from pathlib import Path

import pytest
from sqlalchemy.engine import Connection

from kn.contracts.model import canonical
from tests.integration.stated_source import (
    Record,
    evidence_rows,
    exported_records,
    ready_source,
)
from tests.integration.test_stated_observations import (
    FIRST,
    HUNDRED,
    ONE,
    SECOND,
    A,
    B,
    objects,
    reading,
)
from tests.interchange.builders import ORG
from tests.interchange.test_package_export import _field

START, END, LATER_END = (
    "2026-01-01T00:00:00Z",
    "2026-07-01T00:00:00Z",
    "2026-09-01T00:00:00.500000Z",
)
NAME = "organization.name"
QUANTITY, PRICE = "stock.quantity", "price.unit_price"

type Interval = tuple[str | None, str | None] | None
type Intervals = dict[tuple[str, str], Interval]
STATED: Intervals = {
    (NAME, "{}"): (START, None),
    (QUANTITY, canonical(A)): (None, END),
    (QUANTITY, canonical(B)): None,
    (PRICE, canonical(ONE)): (START, END),
    (PRICE, canonical(HUNDRED)): (START, None),
}


def interval_records(intervals: Intervals = STATED, at: str = FIRST) -> list[Record]:
    """An object field, two stock readings and two price breaks. One break has no price."""
    stated = objects()
    observed = [
        reading(QUANTITY, 40, A, at),
        reading(QUANTITY, 7, B, at),
        reading(PRICE, "0.42", ONE, at),
        reading(PRICE, "0.31", HUNDRED, at),
    ]
    del observed[3]["fields"][0]["value"]
    observed[3]["fields"][0]["missing_reason"] = "requires_vendor_quote"
    (organization,) = (item for item in stated if item["kn_id"] == ORG)
    for field in (_field(organization, NAME), *(item["fields"][0] for item in observed)):
        interval = intervals[field["field_id"], canonical(field.get("conditions") or {})]
        if interval is not None:
            field["validity"] = dict(zip(("valid_from", "valid_to"), interval, strict=True))
    return stated + observed


def stated_intervals(records: list[Record]) -> Intervals:
    """The interval of each field that the records of an export state."""
    found: Intervals = {}
    for record in records:
        for field in record["fields"]:
            interval = field.get("validity")
            key = field["field_id"], canonical(field.get("conditions") or {})
            if key in STATED:
                found[key] = interval and (interval["valid_from"], interval["valid_to"])
    return found


@pytest.mark.parametrize("at", [FIRST, SECOND], ids=["same-fetch", "later-fetch"])
def test_a_statement_that_changes_only_its_interval_is_current(
    seeded_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, at: str
) -> None:
    source = ready_source(seeded_connection, monkeypatch, tmp_path)
    source.load(*interval_records())
    assert stated_intervals(exported_records(seeded_connection)) == STATED
    changed: Intervals = {
        **STATED,
        (QUANTITY, canonical(A)): (None, LATER_END),
        (QUANTITY, canonical(B)): (START, None),
        (PRICE, canonical(ONE)): None,
        (PRICE, canonical(HUNDRED)): (START, LATER_END),
    }
    assert source.load(*interval_records(changed, at)) == 4
    assert stated_intervals(exported_records(seeded_connection)) == changed
    source.rebuilds_give(evidence_rows(seeded_connection))
    assert stated_intervals(exported_records(seeded_connection)) == changed
