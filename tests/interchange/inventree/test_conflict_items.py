"""Review items for exchange conflicts keep objects, values and later edits apart."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from kn.evidence.reviews import ReviewItem
from kn.interchange.inventree.export.model import PlanConflict
from kn.interchange.inventree.export.review import opened_conflicts
from kn.interchange.sync.journal import Journal
from kn.interchange.sync.reviews import open_conflicts, review_item
from tests.sample_keys import sample_key

AT = datetime(2026, 1, 1, tzinfo=UTC)
PART = "kn:019b76da-a800-7000-8000-0000000000a4"
CONFLICT = PlanConflict(
    resource="part",
    class_id="core.manufacturer_part",
    kn_id=PART,
    series="",
    counterpart_key="42",
    field_id="part.mpn",
    kn_value="LM358",
    counterpart_value="LM358DR",
    reason="counterpart_changed",
    scale=None,
)


def _items(*conflicts: PlanConflict, counterpart: str = "fixture-one") -> list[ReviewItem]:
    return [review_item(item) for item in opened_conflicts(conflicts, counterpart, AT)]


def test_one_native_id_on_two_counterparts_gives_two_items() -> None:
    (first,) = _items(CONFLICT)
    (second,) = _items(CONFLICT, counterpart="fixture-two")
    assert first.key != second.key and first.candidates != second.candidates
    assert (first.kn_id, first.fact_key) == (second.kn_id, second.fact_key)
    # A repeated plan opens the same item again.
    assert _items(CONFLICT) == [first]


@pytest.mark.parametrize(
    "change",
    [
        {"counterpart_key": "43"},
        {"series": "param.x"},
        {"kn_value": "LM358A"},
        {"counterpart_value": "LM358D"},
        {"counterpart_value": None},
        {"last_receipt": sample_key("xreceipt")},
    ],
    ids=lambda change: "-".join(change),
)
def test_another_object_value_or_later_edit_is_another_item(change: dict[str, object]) -> None:
    first, second = _items(CONFLICT, replace(CONFLICT, **change))
    assert first.candidates != second.candidates and first.key != second.key


def test_a_repeated_apply_keeps_the_first_opening_time(tmp_path: Path) -> None:
    journal = Journal(tmp_path, "fixture-one")
    other = replace(CONFLICT, counterpart_key="43")
    (first,) = open_conflicts(journal, opened_conflicts((CONFLICT,), "fixture-one", AT))
    later = AT + timedelta(days=1)
    again = open_conflicts(journal, opened_conflicts((CONFLICT, other), "fixture-one", later))
    assert again[0] == first and [item.opened_at for item in again] == [AT, later]
    assert len(journal.read()) == 2
    assert open_conflicts(journal, ()) == ()
