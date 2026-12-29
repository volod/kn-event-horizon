"""Reviewed identity links preserve authoritative ownership and interruption recovery."""

from types import SimpleNamespace

import pytest

from kn.contracts.model import canonical
from kn.identity import disjoint
from kn.identity.events import QUEUE_REF, Event, event
from kn.identity.journal import JournalDraft
from kn.identity.matching.ingest import record, review_event
from kn.identity.matching.resolve import resolve
from kn.identity.model import Link, Match, SourceKey
from kn.identity.state import State
from kn.review.identity import effects, validate_reference
from kn.review.model import Request
from kn.review.protocol import Reviewer, decide
from kn.review.queue import identity_item
from tests.identity.fixtures import LEI, NOW, A, B
from tests.identity.test_matching import observation, profile, registry


def test_accepting_a_candidate_cannot_ignore_an_authoritative_key_owned_elsewhere():
    config = profile()
    state = registry(
        config,
        [
            {"attributes": {"organization.name": "First"}},
            {"attributes": {"organization.name": "Second"}, "lei": LEI},
        ],
    )
    incoming = observation({}, lei=LEI)
    resolved = resolve(state, config, incoming)
    match = Match(
        record=incoming.record,
        profile_digest=config.digest,
        profile_version=config.version,
        candidates=resolved.candidates,
        trace=resolved.trace,
        decision="review",
        review_observation=canonical(incoming.model_dump(mode="json")),
        review_profile=canonical(config.model_dump(mode="json")),
    )
    entry = event(
        match,
        previous=state.events[-1],
        occurred_at=NOW,
        actor="engine",
        reason="fixture",
        evidence="archive:fixture",
    )
    state.apply(entry)
    # The explicit reviewed choice includes both competing candidates.
    item = identity_item(entry)
    choice = item.choice(B)
    review = decide(
        Request(
            request_id="fixture",
            target=item.target,
            queue=choice,
            outcome="accept",
            performed_at=NOW,
            reason="Compared identity",
            evidence="review:fixture",
        ),
        Reviewer("person:fixture", "human", True, frozenset({"workflow"})),
        NOW,
    )
    assert effects(SimpleNamespace(state=state), review)
    # Extend the reviewed candidate set to exercise an operator choosing the conflicting object.
    from kn.review.model import Choice

    conflicting = decide(
        Request(
            request_id="conflict",
            target=item.target,
            queue=Choice(item_id=item.item_id, kind=item.kind, candidates=(A, B), selected=A),
            outcome="accept",
            performed_at=NOW,
            reason="Compared identity",
            evidence="review:fixture",
        ),
        Reviewer("person:fixture", "human", True, frozenset({"workflow"})),
        NOW,
    )
    with pytest.raises(ValueError, match="authoritative"):
        effects(SimpleNamespace(state=state), conflicting)


def test_pending_identity_choice_cannot_replace_a_newer_observation():
    config = profile()
    state = registry(config, [{"attributes": {"organization.name": "Fixture"}}])
    first = observation({"organization.name": "Fixture"})
    match = resolve(state, config, first).model_copy(
        update={
            "review_observation": canonical(first.model_dump(mode="json")),
            "review_profile": canonical(config.model_dump(mode="json")),
        }
    )
    original = event(
        match,
        previous=state.events[-1],
        occurred_at=NOW,
        actor="engine",
        reason="fixture",
        evidence="archive:fixture",
    )
    state.apply(original)
    item = identity_item(original)
    decision = decide(
        Request(
            request_id="pending",
            target=item.target,
            queue=item.choice(A),
            outcome="accept",
            performed_at=NOW,
            reason="Compared identity",
            evidence="review:fixture",
        ),
        Reviewer("person:fixture", "human", True, frozenset({"workflow"})),
        NOW,
    )
    newer = observation({"organization.name": "Fixture"}, version="2")
    latest = resolve(state, config, newer).model_copy(
        update={
            "review_observation": canonical(newer.model_dump(mode="json")),
            "review_profile": canonical(config.model_dump(mode="json")),
        }
    )
    state.apply(
        event(
            latest,
            previous=state.events[-1],
            occurred_at=NOW,
            actor="engine",
            reason="newer observation",
            evidence="archive:fixture",
        )
    )
    with pytest.raises(ValueError, match="stale"):
        effects(SimpleNamespace(state=state), decision)


def _asked(source: str) -> tuple[State, Event]:
    """A record of a source whose only match is the object A."""
    config = profile()
    state = registry(config, [{"attributes": {"organization.name": "Fixture"}}])
    incoming = observation({"organization.name": "Fixture"}).model_copy(
        update={"record": SourceKey(source=source, key="other-host:part")}
    )
    match = resolve(state, config, incoming)
    entry = review_event(
        state.events[-1], config, incoming, match, actor="engine", evidence="archive:fixture"
    )
    state.apply(entry)
    return state, entry


def _rejection(entry: Event):
    item = identity_item(entry)
    return decide(
        Request(
            request_id="rejected",
            target=item.target,
            queue=item.choice(None),
            outcome="reject",
            performed_at=NOW,
            reason="Another company",
            evidence="review:fixture",
        ),
        Reviewer("person:fixture", "human", True, frozenset({"workflow"})),
        NOW,
    )


@pytest.mark.parametrize("source", ["inventree:shop", "interchange:package"])
def test_a_rejected_match_of_any_source_changes_no_identity(source: str) -> None:
    state, entry = _asked(source)
    rejection = _rejection(entry)
    assert effects(SimpleNamespace(state=state), rejection) == ()
    assert entry.event_id not in state.answered
    linked = event(
        Link(
            record=SourceKey(source=source, key="other-host:part"),
            kn_id=A,
            method="review_decision",
        ),
        previous=None,
        occurred_at=NOW,
        actor=rejection.reviewer,
        reason=rejection.reason,
        evidence=rejection.evidence,
        decision_ref=QUEUE_REF + rejection.decision_id,
    )
    with pytest.raises(ValueError, match="differs"):
        validate_reference(linked, rejection)


def test_a_review_is_resolved_again_only_on_request():
    config = profile()
    state = registry(config, [{"attributes": {"organization.name": "Fixture"}}])
    draft = JournalDraft(state)
    incoming = observation({"organization.name": "Fixture"})
    first = record(draft, config, incoming, actor="engine", evidence="archive:fixture")
    assert first.match.decision == "review"
    again = record(draft, config, incoming, actor="engine", evidence="archive:fixture")
    assert (again.match_id, len(state.matches)) == (first.match_id, 1)
    asked = record(
        draft, config, incoming, actor="engine", evidence="archive:fixture", reconsider=True
    )
    assert asked.match_id != first.match_id
    # A later match of the request replaces the review, so that a replay finds the answer.
    assert state.requests[asked.match.trace.request_digest].event_id == asked.match_id


def test_a_candidate_of_a_disjoint_class_cannot_be_accepted(monkeypatch):
    pair = frozenset({"core.organization", "core.product_family"})
    monkeypatch.setattr(disjoint, "disjoint_pairs", lambda: {pair})
    state = registry(profile(), [{"attributes": {"organization.name": "First"}, "lei": LEI}])
    config, incoming = profile("core.product_family"), observation({}, lei=LEI)
    match = resolve(state, config, incoming)
    assert [item.kn_id for item in match.candidates] == [A]
    entry = review_event(
        state.events[-1], config, incoming, match, actor="engine", evidence="archive:fixture"
    )
    state.apply(entry)
    item = identity_item(entry)
    review = decide(
        Request(
            request_id="disjoint",
            target=item.target,
            queue=item.choice(A),
            outcome="accept",
            performed_at=NOW,
            reason="Compared identity",
            evidence="review:fixture",
        ),
        Reviewer("person:fixture", "human", True, frozenset({"workflow"})),
        NOW,
    )
    with pytest.raises(ValueError, match="disjoint"):
        effects(SimpleNamespace(state=state), review)
