"""Reviewed identity links preserve authoritative ownership and interruption recovery."""

from types import SimpleNamespace

import pytest

from kn.contracts.model import canonical
from kn.identity.events import Event, event
from kn.identity.journal import JournalDraft
from kn.identity.matching.ingest import record, review_event
from kn.identity.matching.resolve import resolve
from kn.identity.model import Link, Match, Mint, SourceKey
from kn.identity.state import State
from kn.interchange.package_records import PACKAGE_SOURCE_ID
from kn.review.identity import effects, validate_reference
from kn.review.model import Request
from kn.review.protocol import Reviewer, decide
from kn.review.queue import identity_item
from tests.identity.fixtures import NOW, A, B
from tests.identity.test_matching import observation, profile, registry


def test_accepting_a_candidate_cannot_ignore_an_authoritative_key_owned_elsewhere():
    config = profile()
    state = registry(
        config,
        [
            {"attributes": {"organization.name": "First"}},
            {"attributes": {"organization.name": "Second"}, "lei": "00000000000000000042"},
        ],
    )
    incoming = observation({}, lei="00000000000000000042", aliases=(A,))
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
    first = observation({}, aliases=(A,))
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
    newer = observation({}, version="2", aliases=(A,))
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
    incoming = observation({"organization.name": "Fixture"}, aliases=(A,)).model_copy(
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


def test_only_a_rejected_match_of_a_package_gives_its_record_an_object():
    state, entry = _asked("inventree:shop")
    assert effects(SimpleNamespace(state=state), _rejection(entry)) == ()
    state, entry = _asked(PACKAGE_SOURCE_ID)
    rejection = _rejection(entry)
    planned = effects(SimpleNamespace(state=state), rejection)
    minted, link = planned[0].payload, planned[1].payload
    assert isinstance(minted, Mint) and isinstance(link, Link)
    assert minted.kn_id == link.kn_id != A
    for value in planned:
        validate_reference(value, rejection)
    # An interrupted write continues with the KN ID that it made public, and then adds nothing.
    state.apply(planned[0])
    assert effects(SimpleNamespace(state=state), rejection) == planned[1:]
    assert entry.event_id not in state.answered
    for value in planned[1:]:
        state.apply(value)
    assert effects(SimpleNamespace(state=state), rejection) == ()
    assert entry.event_id in state.answered
    accepted = event(
        Link(record=link.record, kn_id=A, method="review_decision"),
        previous=None,
        occurred_at=NOW,
        actor=rejection.reviewer,
        reason=rejection.reason,
        evidence=rejection.evidence,
        decision_ref=planned[0].decision_ref,
    )
    with pytest.raises(ValueError, match="differs"):
        validate_reference(accepted, rejection)


def test_a_review_is_resolved_again_only_on_request():
    config = profile()
    state = registry(config, [{"attributes": {"organization.name": "Fixture"}}])
    draft = JournalDraft(state)
    incoming = observation({"organization.name": "Fixture"}, aliases=(A,))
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
