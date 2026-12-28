"""The sole ingestion writer for mapped domain data."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.engine import Connection

from kn.contracts.model import Contract
from kn.engine.decisions import LeftOut, Recorded
from kn.engine.identities import UNMINTED, Request, in_identity_order, with_named
from kn.engine.identity_reviews import OpenReview, ReviewNeeded, is_answered
from kn.engine.mapping.model import MappedRecord, RelationRef
from kn.engine.outcomes import RunFailure
from kn.engine.references import with_objects
from kn.evidence.model import Claim
from kn.evidence.values import ObjectValue
from kn.identity import store
from kn.identity.events import Event
from kn.identity.journal import Journal, JournalDraft
from kn.identity.matching.ingest import record
from kn.identity.matching.observe import Observation
from kn.identity.matching.resolve import resolve
from kn.identity.model import Match, SourceKey
from kn.identity.profiles import Profile
from kn.identity.state import RecordKey, State, record_key
from kn.identity.tracking.changes import delivery_position
from kn.identity.tracking.delivery import Delivery, SetItem, SetStatement
from kn.identity.tracking.writer import track
from kn.review.facts import refresh

ACTOR = "engine:ingestion"


@dataclass(frozen=True, slots=True)
class Loaded:
    claims: int
    # Relations left unstated because a target record has no single current object.
    unresolved_relations: int
    # Records that wait for a restoration of their object, or for a class that it has.
    left_out: tuple[LeftOut, ...] = ()


def load_records(
    connection: Connection,
    journal: Journal,
    groups: Sequence[tuple[Profile, Sequence[MappedRecord]]],
    contracts: Sequence[Contract],
    *,
    restoring: bool = False,
) -> Loaded:
    """Resolve every record's identity, then track its claims and project touched facts.

    Identities resolve first, so a relation can target a record of the same batch, and of these an
    object before the ones whose attributes name it. The record of a retired object stays out, and
    the others load. A rebuild is `restoring` and leaves out the same records as the loads did.
    """
    mapped, requests = _ordered(groups)
    recorded = Recorded.of(groups, restoring=restoring)
    store.apply(connection, journal, lambda locked: _prepare(locked, requests, recorded))
    for request in requests:
        _identify(connection, journal, request, recorded)
    state = journal.state()
    left_out = recorded.left_out(state)
    unresolved = 0
    arrived: set[str] = set()
    touched: set[tuple[str, str]] = set()
    for item in mapped:
        if id(item) in left_out:
            continue
        delivery, missing = _with_relations(state, item)
        unresolved += missing
        receipt = track(connection, journal, delivery, actor=ACTOR, clock=_at(delivery.fetched_at))
        for row in receipt.rows:
            if isinstance(row, Claim):
                arrived.add(row.key)
                touched.add((row.kn_id, row.field_id))
    refresh(connection, journal, contracts, touched=touched, arrived=arrived)
    return Loaded(len(arrived), unresolved, tuple(left_out.values()))


def _ordered(
    groups: Sequence[tuple[Profile, Sequence[MappedRecord]]],
) -> tuple[list[MappedRecord], list[Request]]:
    mapped = [item for _, items in groups for item in items]
    requests: list[Request] = [
        (profile, item.observation, item.delivery.archive_record_id)
        for profile, items in groups
        for item in items
    ]
    return mapped, in_identity_order(requests)


def _at(instant: datetime) -> Callable[[], datetime]:
    """Claims record at their archived fetch time, so a replay reproduces them."""
    return lambda: instant


def _identify(
    connection: Connection, journal: Journal, request: Request, recorded: Recorded
) -> None:
    store.apply(connection, journal, lambda locked: _record(locked, request, recorded))


def _record(locked: JournalDraft, request: Request, recorded: Recorded) -> None:
    """Record the match of a request, unless its recorded one or a decided review still holds."""
    profile, incoming, evidence = request
    state = locked.state
    entry = state.requests.get(incoming.fingerprint(profile.digest))
    holds = entry is not None and recorded.holds(state, entry)
    if holds and entry is not None and is_answered(state, entry):
        return
    named = with_named(state, profile, incoming)
    record(locked, profile, named, actor=ACTOR, evidence=evidence, reconsider=not holds)


def _prepare(locked: JournalDraft, requests: Sequence[Request], recorded: Recorded) -> None:
    """Refuse a load with an identity that needs a review, before any of them is journaled.

    The refusal carries every such identity. One that names another of them waits for its decision.
    """
    state = locked.state
    by_request = {
        incoming.fingerprint(profile.digest): (profile, incoming, evidence)
        for profile, incoming, evidence in requests
    }
    pending = state.pending_match()
    planned: dict[RecordKey, str] = {}
    reviews: list[OpenReview] = []
    for profile, incoming, evidence in by_request.values():
        found = _undecided(state, profile, incoming, recorded, planned)
        if found is None:
            continue
        named, match = found
        # Its link is not journaled yet, so a later name cannot find the object there.
        planned[record_key(incoming.record)] = match.selected or match.trace.minted_id or UNMINTED
        if match.decision == "review":
            reviews.append(OpenReview(profile, named, match, evidence))
    if reviews:
        raise ReviewNeeded(reviews)
    if pending is not None:
        _finish_pending(locked, pending, by_request, recorded)


def _undecided(
    state: State,
    profile: Profile,
    incoming: Observation,
    recorded: Recorded,
    planned: Mapping[RecordKey, str],
) -> tuple[Observation, Match] | None:
    """The match that this load gives a record. None when a recorded one holds, or it stays out."""
    saved = state.requests.get(incoming.fingerprint(profile.digest))
    if saved is not None and recorded.holds(state, saved):
        if saved is not state.pending_match():
            return None
        assert isinstance(saved.payload, Match)
        named, match = incoming, saved.payload
    else:
        named = with_named(state, profile, incoming, planned)
        match = resolve(state, profile, named)
    # A name of a record that stays out still finds its retired object.
    return None if match.decision == "left_out" else (named, match)


def _finish_pending(
    locked: JournalDraft,
    pending: Event,
    by_request: Mapping[str, Request],
    recorded: Recorded,
) -> None:
    match = pending.payload
    assert isinstance(match, Match) and match.trace is not None
    retry = by_request.get(match.trace.request_digest)
    if retry is not None:
        _record(locked, retry, recorded)
    elif by_request.keys() - locked.state.requests.keys():
        raise RunFailure("integrity_lost", "blocked")


def _with_relations(state: State, item: MappedRecord) -> tuple[Delivery, int]:
    delivery = with_objects(state, item)
    if not item.relations:
        return delivery, 0
    sets = list(delivery.sets)
    unresolved = 0
    before = delivery_position(state, item.delivery)
    for relation in item.relations:
        statement = _relation(state, relation, before)
        if statement is None:
            unresolved += 1
        else:
            sets.append(statement)
    return delivery.model_copy(update={"sets": tuple(sets)}), unresolved


def _relation(state: State, relation: RelationRef, before: int | None) -> SetStatement | None:
    """The stated targets as object members, or None when any target is not one object."""
    items: dict[str, SetItem] = {}
    for target, locator in relation.targets:
        kn_id = _linked_object(state, target, before)
        if kn_id is None:
            return None
        member = SetItem(value=ObjectValue(kn_id=kn_id), original_value=target.key, locator=locator)
        items.setdefault(member.item_key, member)
    return SetStatement(
        field_id=relation.field_id, locator=relation.locator, items=tuple(items.values())
    )


def _linked_object(state: State, record_key: SourceKey, before: int | None) -> str | None:
    kn_id = state.link_owner(record_key, before)
    if kn_id is None or before is not None:
        return kn_id
    survivors = state.resolve(kn_id)
    return survivors[0] if len(survivors) == 1 else None
