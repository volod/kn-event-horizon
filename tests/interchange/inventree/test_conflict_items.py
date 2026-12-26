"""Review items for exchange conflicts keep the objects of two counterparts apart."""

from datetime import UTC, datetime

from kn.interchange.inventree.export.model import PlanConflict
from kn.interchange.inventree.export.review import review_items

AT = datetime(2026, 1, 1, tzinfo=UTC)
PART = "kn:019b76da-a800-7000-8000-0000000000a4"


def _conflict(key: str = "42", series: str = "") -> PlanConflict:
    return PlanConflict(
        resource="part",
        class_id="core.manufacturer_part",
        kn_id=PART,
        series=series,
        counterpart_key=key,
        field_id="part.mpn",
        kn_value="LM358",
        counterpart_value="LM358DR",
        reason="counterpart_changed",
        scale=None,
    )


def test_one_native_id_on_two_counterparts_gives_two_items() -> None:
    (first,) = review_items((_conflict(),), "fixture-one", AT)
    (second,) = review_items((_conflict(),), "fixture-two", AT)
    assert first.key != second.key and first.candidates != second.candidates
    assert (first.kn_id, first.fact_key) == (second.kn_id, second.fact_key)
    # A repeated plan opens the same item again.
    assert review_items((_conflict(),), "fixture-one", AT) == (first,)


def test_another_object_or_series_is_another_candidate() -> None:
    conflicts = (_conflict(), _conflict(key="43"), _conflict(series="param.x"))
    items = review_items(conflicts, "fixture-one", AT)
    assert len({item.candidates for item in items}) == len(conflicts)
