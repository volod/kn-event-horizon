"""Corrections and retractions across condition sets."""

from datetime import datetime, timedelta
from typing import Any

from kn.evidence.model import Claim
from kn.evidence.projection import history, subjects, successors
from kn.review.model import digest
from tests.evidence.selection_fixtures import CONTEXT, MAKER, T0, policy, stated
from tests.sample_keys import archive_id

STEP = timedelta(hours=1)
COLD = {"temperature_c": 25}
HOT = {"temperature_c": 85}


def _next(previous: Claim, at: datetime, **changes: Any) -> Claim:
    """The record's next version states the field again with the given changes."""
    data = previous.model_dump()
    data.update(
        {
            "source_version_id": digest([previous.source_version_id, "next"]),
            "change_kind": "changed",
            "supersedes": previous.key,
            "recorded_at": at,
            **changes,
        }
    )
    data["evidence"] = {**data["evidence"], "fetch_id": archive_id("fetch-next"), "recorded_at": at}
    return Claim.model_validate(data)


def _facts(claims: list[Claim]) -> dict[str, Any]:
    grouped, unattributed = subjects(claims, lambda kn_id: (kn_id,))
    assert unattributed == []
    retired = successors(claims)
    return {
        subject.conditions_json: history(subject, values, policy(), CONTEXT, retired)
        for subject, values in grouped.items()
    }


def test_a_correction_to_another_condition_set_retires_the_old_value() -> None:
    first = stated(MAKER, "1300", conditions=COLD)
    corrected = _next(first, T0 + STEP, conditions=HOT)
    facts = _facts([first, corrected])
    (cold,) = facts['{"temperature_c":25}']
    assert cold.fact.claim_key == first.key and cold.fact.knowledge_to == corrected.recorded_at
    (hot,) = facts['{"temperature_c":85}']
    assert hot.fact.claim_key == corrected.key and hot.fact.knowledge_to is None


def test_an_emptied_field_under_another_condition_set_still_needs_review() -> None:
    first = stated(MAKER, "1300", conditions=COLD)
    empty = _next(
        first,
        T0 + STEP,
        conditions={},
        change_kind="emptied",
        value={"kind": "missing", "reason": "source_empty"},
        original_value="",
    )
    facts = _facts([first, empty])
    assert list(facts) == ['{"temperature_c":25}']
    held = facts['{"temperature_c":25}'][-1]
    assert held.fact.claim_key == first.key and held.fact.knowledge_to is None
    assert [item.kind for item in held.selection.items] == ["empty_claim"]


def test_a_field_that_is_emptied_again_in_another_context_still_holds_its_value() -> None:
    """The second empty statement supersedes the first one, which has no value of its own."""
    first = stated(MAKER, "1300", conditions=COLD)
    blank = {"kind": "missing", "reason": "source_empty"}
    empty = _next(first, T0 + STEP, change_kind="emptied", value=blank, original_value="")
    again = _next(empty, T0 + 2 * STEP, conditions={}, original_value="-", change_kind="emptied")
    held = _facts([first, empty, again])['{"temperature_c":25}'][-1]
    assert held.fact.claim_key == first.key and held.fact.knowledge_to is None
    assert [item.kind for item in held.selection.items] == ["empty_claim"]


def test_a_late_claim_does_not_move_the_time_at_which_an_older_one_was_replaced() -> None:
    first = stated(MAKER, "1300")
    newest = _next(first, T0 + STEP, original_value="1500 kg")
    late = _next(
        first,
        T0 + 3 * STEP,
        source_version_id=digest("late"),
        original_value="1400 kg",
        precedes=newest.key,
    )
    assert successors([first, newest])[first.key] == newest.recorded_at
    assert successors([first, newest, late])[first.key] == newest.recorded_at
