"""The sole ingestion writer for mapped domain data."""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.archive.model import ArchiveError
from kn.contracts.model import Contract
from kn.engine.claim_withdrawals import Decision, Withdrawn
from kn.engine.decisions import LeftOut, Recorded
from kn.engine.identity_reviews import OpenReview, ReviewNeeded, is_answered
from kn.engine.mapping.model import MappedRecord, RelationRef
from kn.engine.outcomes import RunFailure
from kn.engine.replay_order import RENEWAL_ACTOR, RENEWALS, Journaled
from kn.engine.unknown_claims import EARLIER_MISSING
from kn.evidence.model import Claim
from kn.evidence.read import superseded_subjects
from kn.evidence.store import evidence_tables
from kn.evidence.values import ObjectValue
from kn.identity import store
from kn.identity.events import Event
from kn.identity.journal import Journal, JournalDraft
from kn.identity.matching.ingest import record
from kn.identity.matching.observe import Observation
from kn.identity.matching.resolve import resolve
from kn.identity.model import Match, SourceKey
from kn.identity.profiles import Profile
from kn.identity.state import State
from kn.identity.tracking.changes import delivery_position
from kn.identity.tracking.delivery import Delivery, SetItem, SetStatement
from kn.identity.tracking.stored import MissingPredecessor
from kn.identity.tracking.writer import Receipt, track
from kn.review.facts import Arrived, refresh

ACTOR = "engine:ingestion"

# An observation to resolve, and the archived record that is its evidence.
type Request = tuple[Profile, Observation, str]


@dataclass(frozen=True, slots=True)
class Loaded:
    claims: int
    # Relations left unstated because a target record has no single current object.
    unresolved_relations: int
    # Records that wait for a restoration of their object.
    left_out: tuple[LeftOut, ...] = ()
    # Claims that stay out, because their content was purged before.
    withheld: int = 0


def load_records(
    connection: Connection,
    journal: Journal,
    archive: Archive,
    groups: Sequence[tuple[Profile, Sequence[MappedRecord]]],
    contracts: Sequence[Contract],
    *,
    restoring: bool = False,
    journaled: Journaled = None,
) -> Loaded:
    """Resolve every record's identity, then track its claims and project touched facts.

    Identities resolve first, so a relation can target a record of the same batch. The record of a
    retired object stays out, and the others load. A rebuild is `restoring` and leaves out the same
    records and purged values as the loads did.
    """
    mapped = [item for _, items in groups for item in items]
    requests: list[Request] = [
        (profile, item.observation, item.delivery.archive_record_id)
        for profile, items in groups
        for item in items
    ]
    actor = RENEWAL_ACTOR if journaled in RENEWALS else ACTOR
    recorded = Recorded.of(groups, restoring=restoring)
    store.apply(connection, journal, lambda locked: _prepare(locked, requests, recorded, actor))
    # Two records of one batch can contradict each other, which no state before the load shows.
    asked = [_identify(connection, journal, request, recorded, actor) for request in requests]
    if reviews := [item for item in asked if item is not None]:
        raise ReviewNeeded(reviews)
    state = journal.state()
    left_out = recorded.left_out(state)
    related = [_with_relations(state, item) for item in mapped if id(item) not in left_out]
    decision = _decision(restoring, journaled)
    claims, withheld = track_all(
        connection,
        journal,
        [delivery for delivery, _ in related],
        contracts,
        actor,
        Withdrawn(archive, decision),
    )
    unresolved = sum(missing for _, missing in related)
    return Loaded(claims, unresolved, tuple(left_out.values()), withheld)


def track_all(
    connection: Connection,
    journal: Journal,
    deliveries: Iterable[Delivery],
    contracts: Sequence[Contract],
    actor: str,
    withdrawals: Withdrawn,
) -> tuple[int, int]:
    """Track deliveries whose records have their objects, and project touched facts.

    Return how many claims were stated and how many stay out.
    """
    claims: list[Claim] = []
    confirmed: set[str] = set()
    withheld: set[str] = set()
    for delivery in deliveries:
        receipt = _track(connection, journal, delivery, actor, withdrawals)
        claims += (row for row in receipt.rows if isinstance(row, Claim))
        withheld |= receipt.withheld
        confirmed |= receipt.confirmed
    arrived = Arrived(frozenset(claim.key for claim in claims), frozenset(confirmed))
    touched = {(claim.kn_id, claim.field_id) for claim in claims}
    # A fragment that moved to another parent ends the facts of the object that it described.
    touched |= superseded_subjects(connection, evidence_tables(), claims)
    refresh(connection, journal, contracts, touched=touched, arrived=arrived)
    return len(arrived.claims - withheld), len(withheld)


def _track(
    connection: Connection,
    journal: Journal,
    delivery: Delivery,
    actor: str,
    withdrawals: Withdrawn,
) -> Receipt:
    clock = _at(delivery.fetched_at)
    try:
        return track(
            connection, journal, delivery, actor=actor, clock=clock, withdrawals=withdrawals
        )
    except MissingPredecessor:
        raise ArchiveError(EARLIER_MISSING, capture=delivery.archive_record_id) from None


def _decision(restoring: bool, journaled: Journaled) -> Decision:
    if journaled == "renewing":
        return "as_withheld"
    return "as_recorded" if restoring else "by_purge"


def _at(instant: datetime) -> Callable[[], datetime]:
    """Claims record at their archived fetch time, so a replay reproduces them."""
    return lambda: instant


def _identify(
    connection: Connection, journal: Journal, request: Request, recorded: Recorded, actor: str
) -> OpenReview | None:
    return store.apply(
        connection, journal, lambda locked: _record(locked, request, recorded, actor)
    )


def _record(
    locked: JournalDraft, request: Request, recorded: Recorded, actor: str
) -> OpenReview | None:
    """Record the match of a request, unless its recorded one or a decided review still holds.

    Return the review that a person has to decide first.
    """
    profile, incoming, evidence = request
    state = locked.state
    entry = state.requests.get(incoming.fingerprint(profile.digest))
    holds = entry is not None and recorded.holds(state, entry)
    if holds and entry is not None and is_answered(state, entry):
        return None
    match = record(
        locked, profile, incoming, actor=actor, evidence=evidence, reconsider=not holds
    ).match
    return OpenReview(profile, incoming, match, evidence) if match.decision == "review" else None


def _prepare(
    locked: JournalDraft, requests: Sequence[Request], recorded: Recorded, actor: str
) -> None:
    """Refuse a load with an identity that needs a review, before any of them is journaled.

    The refusal carries every such identity.
    """
    state = locked.state
    by_request = {
        incoming.fingerprint(profile.digest): (profile, incoming, evidence)
        for profile, incoming, evidence in requests
    }
    pending = state.pending_match()
    reviews: list[OpenReview] = []
    for profile, incoming, evidence in by_request.values():
        match = _match(state, profile, incoming, recorded)
        if match is not None and match.decision == "review":
            reviews.append(OpenReview(profile, incoming, match, evidence))
    if reviews:
        raise ReviewNeeded(reviews)
    if pending is not None:
        _finish_pending(locked, pending, by_request, recorded, actor)


def _match(
    state: State, profile: Profile, incoming: Observation, recorded: Recorded
) -> Match | None:
    """The match that this load gives a record, or none when a recorded one holds."""
    saved = state.requests.get(incoming.fingerprint(profile.digest))
    if saved is not None and recorded.holds(state, saved):
        return None
    return resolve(state, profile, incoming)


def _finish_pending(
    locked: JournalDraft,
    pending: Event,
    by_request: Mapping[str, Request],
    recorded: Recorded,
    actor: str,
) -> None:
    match = pending.payload
    assert isinstance(match, Match) and match.trace is not None
    retry = by_request.get(match.trace.request_digest)
    if retry is not None:
        _record(locked, retry, recorded, actor)
    elif by_request.keys() - locked.state.requests.keys():
        raise RunFailure("integrity_lost", "blocked")


def _with_relations(state: State, item: MappedRecord) -> tuple[Delivery, int]:
    delivery = item.delivery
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
