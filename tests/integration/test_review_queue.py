"""Review decisions apply once, reattach, report orphans, and preserve human scope."""

from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy.engine import Connection

from kn.contracts.registry import registered_contracts
from kn.db.rebuild import rebuild
from kn.evidence.fact_store import write
from kn.evidence.projection import history as fact_history
from kn.evidence.ranking import Context
from kn.evidence.selection import Subject
from kn.evidence.store import evidence_tables, record
from kn.identity.journal import Journal as IdentityJournal
from kn.identity.matching.ingest import submit as ingest
from kn.identity.model import Attribute, Identifier, Link
from kn.keys.forms import KeyFormError
from kn.review.fact_scope import applied
from kn.review.journal import Journal
from kn.review.model import Decision, Request
from kn.review.protocol import Reviewer
from kn.review.queue import items
from kn.review.queue_replay import attachment_state, reattach
from kn.review.queue_store import submit
from kn.review.reversal import OpposedDecision
from kn.review.selection import accepted_reviews
from kn.review.targets import ContractResolver
from tests.evidence.selection_fixtures import (
    CONTEXT,
    MAKER,
    MAKER_THREE,
    MAKER_TWO,
    T0,
    policy,
    stated,
)
from tests.identity.fixtures import LEI
from tests.identity.test_matching import observation, profile
from tests.sample_keys import sample_key

ACTOR = Reviewer("person:reviewer", "human", True, frozenset({"workflow", "factual"}))


def request(
    item,
    selected,
    *,
    name="fixture-decision",
    outcome="accept",
    predecessors=(),
    at=T0 + timedelta(hours=1),
):
    return Request(
        request_id=name,
        target=item.target,
        queue=item.choice(selected),
        outcome=outcome,
        performed_at=at,
        reason="Compared fixture evidence",
        evidence="review:fixture",
        predecessors=predecessors,
    )


def prepare(connection, tmp_path):
    rebuild(connection, data_dir=tmp_path)
    return ContractResolver.registered(registered_contracts()), evidence_tables()


def test_fact_queue_idempotency_rejection_revocation_and_orphans(
    rebuild_connection: Connection, tmp_path: Path
):
    connection = rebuild_connection
    resolver, tables = prepare(connection, tmp_path)
    claims = [stated(MAKER, "1250"), stated(MAKER_TWO, "1300")]
    record(connection, claims)
    subject = Subject.of(claims[0])
    write(connection, fact_history(subject, claims, policy(), CONTEXT))
    item = next(iter(items(connection, resolver, IdentityJournal(tmp_path)).values()))
    review = request(item, claims[0].key)
    first = submit(
        connection,
        tmp_path,
        "fixture",
        resolver,
        review,
        lambda: ACTOR,
        lambda: review.performed_at,
    )
    assert (
        submit(
            connection,
            tmp_path,
            "fixture",
            resolver,
            review,
            lambda: ACTOR,
            lambda: T0 + timedelta(days=1),
        )
        == first
    )
    assert len(Journal(tmp_path, "fixture").read()) == 1
    reviews = accepted_reviews(applied(connection))
    assert reviews.selected == {claims[0].key: first.recorded_at}
    selected = fact_history(
        subject, claims, policy(), Context(ranks=CONTEXT.ranks, reviews=reviews)
    )
    assert selected[-1].fact.claim_key == claims[0].key
    write(connection, selected)
    reject = request(
        item,
        claims[0].key,
        name="reject",
        outcome="reject",
        predecessors=(first.decision_id,),
        at=T0 + timedelta(hours=2),
    )
    rejected = submit(
        connection,
        tmp_path,
        "fixture",
        resolver,
        reject,
        lambda: ACTOR,
        lambda: reject.performed_at,
    )
    assert accepted_reviews(applied(connection)).rejected == {claims[0].key: rejected.recorded_at}
    revoke = request(
        item,
        claims[0].key,
        name="revoke",
        outcome="revoke",
        predecessors=(rejected.decision_id,),
        at=T0 + timedelta(hours=3),
    )
    submit(
        connection,
        tmp_path,
        "fixture",
        resolver,
        revoke,
        lambda: ACTOR,
        lambda: revoke.performed_at,
    )
    assert accepted_reviews(applied(connection)).selected == {}
    assert accepted_reviews(applied(connection)).rejected == {}
    assert all(row["state"] == "applied" for row in reattach(connection, tmp_path, resolver))
    connection.execute(tables["selection_outcomes"].delete())
    connection.execute(tables["canonical_facts"].delete())
    connection.execute(tables["claims"].delete())
    assert {row["state"] for row in reattach(connection, tmp_path, resolver)} == {"orphan"}


def test_a_rejected_claim_returns_only_by_a_decision_that_names_the_rejection(
    rebuild_connection: Connection, tmp_path: Path
):
    connection = rebuild_connection
    resolver, _ = prepare(connection, tmp_path)
    claims = [stated(MAKER, "1250"), stated(MAKER_TWO, "1300")]
    later = stated(MAKER_THREE, "1400", at=T0 + timedelta(hours=2))
    record(connection, [*claims, later])
    subject = Subject.of(claims[0])
    write(connection, fact_history(subject, claims, policy(), CONTEXT))
    write(connection, fact_history(subject, [*claims, later], policy(), CONTEXT))
    queue = items(connection, resolver, IdentityJournal(tmp_path)).values()
    first, second = sorted(queue, key=lambda item: len(item.candidates))
    value = claims[0].key
    assert value in first.candidates and value in second.candidates

    def decide(domain, review):
        return submit(
            connection,
            tmp_path,
            domain,
            resolver,
            review,
            lambda: ACTOR,
            lambda: review.performed_at,
        )

    rejected = decide("one", request(first, value, outcome="reject", at=T0 + timedelta(hours=3)))
    accept = request(second, value, name="accept", at=T0 + timedelta(hours=4))
    with pytest.raises(OpposedDecision) as error:
        decide("two", accept)
    assert error.value.earlier == rejected
    assert applied(connection) == (rejected,) and Journal(tmp_path, "two").read() == ()
    informed = accept.model_copy(update={"override": rejected.decision_id})
    accepted = decide("two", informed)
    # A retry of the recorded decision is no second reversal.
    assert decide("two", informed) == accepted
    reviews = accepted_reviews(applied(connection))
    assert (reviews.selected, reviews.rejected) == ({value: accepted.recorded_at}, {})
    context = Context(ranks=CONTEXT.ranks, reviews=reviews)
    assert fact_history(subject, [*claims, later], policy(), context)[-1].fact.claim_key == value


def test_accepted_identity_match_records_link_keys_attributes_and_replays(
    rebuild_connection: Connection, tmp_path: Path
):
    connection = rebuild_connection
    resolver, _ = prepare(connection, tmp_path)
    identity = IdentityJournal(tmp_path)
    config = profile()
    first = ingest(
        connection,
        identity,
        config,
        observation(
            {"organization.name": "Fixture Company", "organization.domain": "fixture.example"},
            source="fixture:known",
        ),
        actor="engine",
        evidence="archive:fixture",
    )
    incoming = observation({"organization.name": "Fixture Company"}, source="fixture:new", lei=LEI)
    pending = ingest(
        connection, identity, config, incoming, actor="engine", evidence="archive:fixture"
    )
    assert pending.match.decision == "review"
    item = next(
        item
        for item in items(connection, resolver, identity).values()
        if item.details.get("match_id") == pending.match_id
    )
    undecided = identity.read()
    # Its attributes would count as older than those of the import, and the match would come back.
    early = request(item, first.kn_id, at=incoming.observed_at - timedelta(seconds=1))
    with pytest.raises(ValueError, match="cannot be older than the observation"):
        submit(connection, tmp_path, "fixture", resolver, early, lambda: ACTOR, lambda: T0)
    assert (identity.read(), Journal(tmp_path, "fixture").read()) == (undecided, ())
    review = request(item, first.kn_id)
    accepted = submit(
        connection,
        tmp_path,
        "fixture",
        resolver,
        review,
        lambda: ACTOR,
        lambda: review.performed_at,
    )
    state = identity.state()
    assert any(
        h.kn_id == first.kn_id and h.ended_event is None for h in state.links(incoming.record)
    )
    payloads = [
        e.payload for e in state.events if e.decision_ref == "queue-review:" + accepted.decision_id
    ]
    assert any(isinstance(p, Link) and p.method == "review_decision" for p in payloads)
    assert any(
        isinstance(p, Identifier) and p.value == incoming.authoritative[0].value for p in payloads
    )
    assert any(isinstance(p, Attribute) and p.record == incoming.record for p in payloads)
    before = identity.read()
    assert (
        submit(
            connection,
            tmp_path,
            "fixture",
            resolver,
            review,
            lambda: ACTOR,
            lambda: review.performed_at,
        )
        == accepted
    )
    assert identity.read() == before
    from kn.identity import store as identity_store

    identity_store.replay(connection, identity)
    assert accepted.decision_id in {e.decision_id for e in applied(connection)}


def test_a_direct_decision_on_a_retired_key_is_refused_and_not_an_orphan(
    rebuild_connection, tmp_path
):
    connection = rebuild_connection
    resolver, _ = prepare(connection, tmp_path)
    claim = stated(MAKER, "1250")
    record(connection, [claim])
    target = resolver.dataset("kn.core.evidence", "claims").target(claim.row(), "workflow")
    (part,) = target.key
    for value, state in ((sample_key("claim", "absent"), "orphan"), ("a" * 64, None)):
        cited = target.model_copy(update={"key": (part.model_copy(update={"value": value}),)})
        event = Decision.model_construct(queue=None, target=cited)
        if state is None:
            with pytest.raises(KeyFormError):
                attachment_state(connection, resolver, {}, event)
        else:
            assert attachment_state(connection, resolver, {}, event) == state
