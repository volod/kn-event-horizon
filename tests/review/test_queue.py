"""Queue content binding, explicit revocation and deterministic selection inputs."""

from datetime import timedelta
from itertools import permutations
from pathlib import Path

import pytest

from kn.evidence.model import Claim
from kn.evidence.ranking import Context
from kn.evidence.read import claim as read_claim
from kn.review.journal import Journal
from kn.review.model import Choice, ItemRecord, Request, digest
from kn.review.protocol import decide
from kn.review.queue_model import domain_name
from kn.review.reversal import OpposedDecision, check_reversal
from kn.review.selection import accepted_reviews, dispute_rates, latest
from tests.evidence.fixtures import one_of_each
from tests.evidence.selection_fixtures import (
    AGGREGATOR,
    MAKER,
    MAKER_TWO,
    RANKS,
    T0,
    choose,
    name,
    policy,
    stated,
)
from tests.review.test_protocol import NOW, reviewer, target
from tests.sample_keys import KN_ID, sample_key

ITEM, CLAIM = sample_key("reviewitem"), sample_key("claim")
RECORD = ItemRecord(
    kn_id=KN_ID,
    field_id="part.supply_voltage_max",
    fact_key=sample_key("fact"),
    reason_code="fixture",
    opened_by="fixture",
    opened_at=NOW,
)


OTHER_ITEM = sample_key("reviewitem", "second")


def decision(outcome="accept", parents=(), at=NOW, **choice):
    return decide(
        Request(
            request_id=f"{outcome}-{at.isoformat()}",
            target=target(version=digest(choice.get("item", ITEM))),
            outcome=outcome,
            performed_at=at,
            reason="Checked fixture",
            evidence="review:fixture",
            predecessors=parents,
            override=choice.get("override"),
            queue=Choice(
                item_id=choice.get("item", ITEM),
                kind="fact_conflict",
                candidates=(CLAIM, sample_key("claim", "other")),
                selected=choice.get("selected", CLAIM),
                record=RECORD,
            ),
        ),
        reviewer(),
        at,
    )


def test_applied_reviews_preserve_history_and_revocation_for_every_replay_order():
    accepted = decision()
    revoked = decision("revoke", (accepted.decision_id,), NOW + timedelta(hours=1))
    for events in permutations((accepted, revoked)):
        result = accepted_reviews(events)
        assert result.selected == {}
        assert result.at(NOW).selected == {CLAIM: NOW}
        assert result.at(revoked.recorded_at).selected == {}
        assert result.times() == {NOW, revoked.recorded_at}


def _kept(item: str, candidates: tuple[str, ...], selected: str, at):
    """An accepted fixed-value review on its own item that keeps the selected claim."""
    return decide(
        Request(
            request_id=f"keep-{item}",
            target=target(version=digest(item)),
            outcome="accept",
            performed_at=at,
            reason="Checked fixture",
            evidence="review:fixture",
            queue=Choice(
                item_id=item,
                kind="fixed_value_change",
                candidates=candidates,
                selected=selected,
                record=RECORD,
            ),
        ),
        reviewer(),
        at,
    )


def test_a_claim_accepted_in_two_items_settles_the_same_challengers_in_every_order():
    hour = timedelta(hours=1)
    held = stated(AGGREGATOR, name("Acme"), at=T0)
    early = stated(MAKER, name("Acme Corp"), at=T0 + hour)
    late = stated(MAKER_TWO, name("ACME Inc"), at=T0 + 3 * hour)
    first = _kept(ITEM, (held.key, early.key), held.key, T0 + 2 * hour)
    second = _kept(
        sample_key("reviewitem", "second"), (held.key, late.key), held.key, T0 + 4 * hour
    )
    for events in permutations((first, second)):
        reviews = accepted_reviews(events)
        assert reviews.selected == {held.key: second.recorded_at}
        context = Context(ranks=RANKS, reviews=reviews)
        chosen = choose([held, early, late], policy(mode="fixed"), context, T0 + 5 * hour)
        assert chosen is not None and chosen.fact.claim_key == held.key
        assert chosen.items == ()


def test_independent_decisions_conflict_instead_of_last_writer_winning():
    first = decision()
    second = decision("reject", at=NOW + timedelta(minutes=1))
    assert accepted_reviews([second, first]).selected == {}
    assert accepted_reviews([second, first]).rejected == {}
    resolved = decision(
        "supersede", (first.decision_id, second.decision_id), NOW + timedelta(hours=1)
    )
    assert accepted_reviews([resolved, first, second]).selected == {CLAIM: resolved.recorded_at}


def test_the_latest_decision_about_a_claim_wins_across_items_in_every_order():
    hour = timedelta(hours=1)
    rejected = decision("reject")
    accepted = decision(at=NOW + hour, item=OTHER_ITEM, override=rejected.decision_id)
    revoked = decision("revoke", (accepted.decision_id,), NOW + 2 * hour, item=OTHER_ITEM)
    for events in permutations((rejected, accepted, revoked)):
        result = accepted_reviews(events)
        assert result.at(NOW).rejected == {CLAIM: NOW}
        assert result.at(NOW + hour).selected == {CLAIM: NOW + hour}
        assert result.at(NOW + hour).rejected == {}
        # Without the later decision the earlier one stands again.
        assert result.selected == {} and result.rejected == {CLAIM: NOW}
    sources = {CLAIM: "fixture:source"}
    assert dispute_rates([rejected, accepted], sources)[0]["disputed"] == 0
    assert dispute_rates([rejected, accepted, revoked], sources)[0]["disputed"] == 1


def test_decisions_recorded_together_keep_the_rejection():
    together = [decision("reject"), decision(item=OTHER_ITEM)]
    for events in permutations(together):
        assert accepted_reviews(events).rejected == {CLAIM: NOW}
        assert accepted_reviews(events).selected == {}


def test_acceptances_recorded_together_name_one_decision_in_every_order():
    together = [_kept(item, (CLAIM,), CLAIM, NOW) for item in (ITEM, OTHER_ITEM)]
    named = {latest(events)[CLAIM].decision_id for events in permutations(together)}
    assert len(named) == 1


@pytest.mark.parametrize(("before", "after"), [("reject", "accept"), ("accept", "reject")])
def test_a_reversal_is_refused_until_the_person_names_the_earlier_decision(before, after):
    hour = timedelta(hours=1)
    earlier = decision(before)
    later = decision(after, at=NOW + hour, item=OTHER_ITEM)
    with pytest.raises(OpposedDecision) as error:
        check_reversal([earlier], later)
    assert error.value.diagnostic() == {
        "decision_id": earlier.decision_id,
        "item_id": ITEM,
        "outcome": before,
        "reviewer": earlier.reviewer,
        "performed_at": earlier.performed_at.isoformat(),
        "reason": earlier.reason,
    }
    informed = decision(after, at=NOW + hour, item=OTHER_ITEM, override=earlier.decision_id)
    check_reversal([earlier], informed)
    # The informed decision settles the question, so an equal later decision needs no override.
    third = decision(after, at=NOW + 2 * hour, item=sample_key("reviewitem", "third"))
    check_reversal([earlier, informed], third)
    for wrong in (later.decision_id, earlier.decision_id):
        with pytest.raises(ValueError, match="does not oppose"):
            check_reversal([], decision(after, item=OTHER_ITEM, override=wrong))


def test_a_decision_on_the_same_item_or_another_claim_is_no_reversal():
    earlier = decision("reject")
    check_reversal([earlier], decision("supersede", (earlier.decision_id,), NOW))
    other = sample_key("claim", "other")
    check_reversal([earlier], decision(item=OTHER_ITEM, selected=other))


def test_source_dispute_rates_count_claims_once_and_clear_on_revocation():
    rejected = decision("reject")
    assert dispute_rates([rejected, rejected], {CLAIM: "fixture:source"}) == [
        {"source_id": "fixture:source", "reviewed": 1, "disputed": 1, "dispute_rate": 1.0}
    ]
    revoked = decision("revoke", (rejected.decision_id,), NOW + timedelta(hours=1))
    assert dispute_rates([rejected, revoked], {CLAIM: "fixture:source"}) == []


def test_domain_journal_retains_old_wire_events_and_refuses_path_escape(tmp_path: Path):
    event = decision()
    journal = Journal(tmp_path, "fixture")
    assert journal.append(event) and not journal.append(event)
    assert journal.read() == (event,)
    assert journal.path.parent == tmp_path / "decisions" / "fixture"
    for value in ("../escape", "/tmp", "", "a/b", "."):
        with pytest.raises(ValueError):
            domain_name(value)


def test_claim_storage_round_trip_keeps_exact_reviewed_versions():
    for value in one_of_each():
        if isinstance(value, Claim):
            restored = read_claim(value.row(), value.evidence)
            assert restored == value and restored.key == value.key


def test_domain_journal_syncs_the_decisions_directory_entry(tmp_path, monkeypatch):
    from kn.review import journal as module

    synced = []
    monkeypatch.setattr(module, "_sync_directory", synced.append)
    Journal(tmp_path, "fixture").append(decision())
    assert tmp_path in synced
