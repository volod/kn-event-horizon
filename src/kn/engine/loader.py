"""The sole ingestion writer for mapped domain data."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.engine import Connection

from kn.contracts.model import Contract
from kn.engine.mapping.model import MappedRecord, RelationRef
from kn.engine.outcomes import RunFailure
from kn.engine.references import with_objects
from kn.evidence.model import Claim
from kn.evidence.values import ObjectValue
from kn.identity import store
from kn.identity.journal import Journal, LockedJournal
from kn.identity.matching.ingest import record, submit
from kn.identity.matching.observe import Observation
from kn.identity.matching.resolve import resolve
from kn.identity.model import Match, SourceKey
from kn.identity.profiles import Profile
from kn.identity.state import State
from kn.identity.tracking.changes import delivery_position
from kn.identity.tracking.claims import MissingPredecessor
from kn.identity.tracking.delivery import Delivery, SetItem, SetStatement
from kn.identity.tracking.writer import track
from kn.review.facts import refresh

ACTOR = "engine:ingestion"

# An observation to resolve, and the archived record that is its evidence.
type Request = tuple[Profile, Observation, str]


@dataclass(frozen=True, slots=True)
class Loaded:
    claims: int
    # Relations left unstated because a target record has no single current object.
    unresolved_relations: int
    # Deliveries left for a later replay, because their predecessor is not restored yet.
    deferred: int = 0


def load_records(
    connection: Connection,
    journal: Journal,
    groups: Sequence[tuple[Profile, Sequence[MappedRecord]]],
    contracts: Sequence[Contract],
    *,
    identities: Sequence[Request] = (),
    defer: bool = False,
) -> Loaded:
    """Resolve every record's identity, then track its claims and project touched facts.

    Identities resolve first, so a relation can target a record of the same batch. `identities` are
    those of further records, which a value names and which state nothing themselves. A rebuild sets
    `defer` for sources whose replay order can differ from their journal order: a delivery whose
    predecessor is not stored is counted and not loaded, and the caller loads the batch again.
    """
    mapped = [(profile, item) for profile, items in groups for item in items]
    requests: list[Request] = [
        (profile, item.observation, item.delivery.archive_record_id) for profile, item in mapped
    ]
    requests += identities
    store.apply(connection, journal, lambda locked: _prepare(locked, requests))
    for profile, incoming, evidence in requests:
        submit(connection, journal, profile, incoming, actor=ACTOR, evidence=evidence)
    state = journal.state()
    unresolved = deferred = 0
    arrived: set[str] = set()
    touched: set[tuple[str, str]] = set()
    for _, item in mapped:
        delivery, missing = _with_relations(state, item)
        unresolved += missing
        try:
            receipt = track(
                connection, journal, delivery, actor=ACTOR, clock=_at(delivery.fetched_at)
            )
        except MissingPredecessor:
            if not defer:
                raise
            deferred += 1
            continue
        for row in receipt.rows:
            if isinstance(row, Claim):
                arrived.add(row.key)
                touched.add((row.kn_id, row.field_id))
    refresh(connection, journal, contracts, touched=touched, arrived=arrived)
    return Loaded(len(arrived), unresolved, deferred)


def _at(instant: datetime) -> Callable[[], datetime]:
    """Claims record at their archived fetch time, so a replay reproduces them."""
    return lambda: instant


def _prepare(locked: LockedJournal, requests: Sequence[Request]) -> None:
    state = locked.state
    by_request = {
        incoming.fingerprint(profile.digest): (profile, incoming, evidence)
        for profile, incoming, evidence in requests
    }
    pending = state.pending_match()
    for request, (profile, incoming, _) in by_request.items():
        saved = state.requests.get(request)
        match = saved.payload if saved is not None else resolve(state, profile, incoming)
        if not isinstance(match, Match) or match.decision == "review":
            raise RunFailure("integrity_lost", "blocked")
    if pending is not None:
        match = pending.payload
        assert isinstance(match, Match) and match.trace is not None
        retry = by_request.get(match.trace.request_digest)
        if retry is not None:
            profile, incoming, evidence = retry
            record(locked, profile, incoming, actor=ACTOR, evidence=evidence)
        elif by_request.keys() - state.requests.keys():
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
