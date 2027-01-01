"""Pure replay validation. Invalid events never reach the durable append boundary."""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime

from kn.identity.attribute_index import AttributeIndex
from kn.identity.classes import ClassIndex, ClassStatement, StatementKey
from kn.identity.events import QUEUE_REF, REVIEW_REF, Event
from kn.identity.issuers import same_issuer
from kn.identity.match_records import check_match, check_match_link
from kn.identity.model import (
    Attribute,
    ChangeSet,
    ClassStated,
    Identifier,
    Link,
    Match,
    Mint,
    Seen,
    SourceKey,
    Version,
)
from kn.identity.tracking.replay import record_change_set, record_sighting, record_version

PENDING_MATCH = "retry the pending identity match before recording another"
type RecordKey = tuple[str, str]


def record_key(record: SourceKey) -> RecordKey:
    return record.source, record.key


@dataclass
class Object:
    kn_id: str
    anchor: SourceKey
    mint_event: str
    revision_event: str
    state: str = "active"
    successors: tuple[str, ...] = ()
    # Journal sequence of the merge or split that gave the object its successors.
    succeeded_at: int = 0


@dataclass
class Holding:
    event: Event
    kn_id: str
    ended_event: str | None = None
    ended_sequence: int | None = None
    prior_owners: list[tuple[int, str]] = field(default_factory=list)

    def was_active(self, before: int) -> bool:
        return self.event.sequence < before and (
            self.ended_sequence is None or self.ended_sequence >= before
        )

    def owner_before(self, before: int) -> str:
        return next((owner for at, owner in self.prior_owners if at >= before), self.kn_id)


@dataclass
class ChangedRows:
    """Mutable rows touched by a suffix, including redirect ancestors."""

    objects: set[str] = field(default_factory=set)
    records: set[str] = field(default_factory=set)
    holdings: set[str] = field(default_factory=set)
    redirects: set[str] = field(default_factory=set)
    classes: set[StatementKey] = field(default_factory=set)


@dataclass
class State:
    events: list[Event] = field(default_factory=list)
    objects: dict[str, Object] = field(default_factory=dict)
    records: dict[str, SourceKey] = field(default_factory=dict)
    last_seen: dict[str, datetime] = field(default_factory=dict)
    holdings: dict[str, Holding] = field(default_factory=dict)
    versions: dict[str, Version] = field(default_factory=dict)
    matches: dict[str, Match] = field(default_factory=dict)
    changes: dict[str, ChangeSet] = field(default_factory=dict)
    redirects: dict[str, tuple[str, ...]] = field(default_factory=dict)
    # Lookup indexes keep validation and resolution linear in the length of the history.
    anchors: dict[RecordKey, str] = field(default_factory=dict)
    record_links: dict[RecordKey, list[str]] = field(default_factory=dict)
    identifier_keys: dict[tuple[str, str], list[str]] = field(default_factory=dict)
    version_keys: dict[tuple[str, str, str], str] = field(default_factory=dict)
    record_versions: dict[str, list[str]] = field(default_factory=dict)
    version_changes: dict[str, str] = field(default_factory=dict)
    # Journal sequence of each sighting, version and change set, for as-of comparisons.
    sightings: dict[tuple[str, str], int] = field(default_factory=dict)
    positions: dict[str, int] = field(default_factory=dict)
    seen: dict[str, Seen] = field(default_factory=dict)
    # The change sets and sightings of each record in journal order, and the records with a late claim
    # after which newer observations state their reading again.
    tracked: dict[str, list[str]] = field(default_factory=dict)
    restated: set[str] = field(default_factory=set)
    # The latest match of each request. A request is matched again only when its match no longer holds.
    requests: dict[str, Event] = field(default_factory=dict)
    last_match: Event | None = None
    # The latest match of each record, and the matches whose review a person's decision answered.
    record_matches: dict[RecordKey, str] = field(default_factory=dict)
    answered: set[str] = field(default_factory=set)
    reviewed: list[Event] = field(default_factory=list)
    # Every event that cites a decision, so restoring reviews does not scan the whole history.
    decided: list[Event] = field(default_factory=list)
    owner_keys: dict[str, dict[str, None]] = field(default_factory=dict)
    redirect_sources: dict[str, set[str]] = field(default_factory=dict)
    attributes: AttributeIndex = field(default_factory=AttributeIndex)
    classes: ClassIndex = field(default_factory=ClassIndex)
    dirty: ChangedRows | None = None

    def active(self, kn_id: str) -> Object:
        item = self.objects.get(kn_id)
        if item is None or item.state != "active":
            raise ValueError("identity transition requires an active object")
        return item

    def record(self, key: SourceKey) -> None:
        record_id = key.record_id
        if record_id not in self.records:
            self.records[record_id] = key
            if self.dirty is not None:
                self.dirty.records.add(record_id)

    def mint(self, payload: Mint, event: Event) -> None:
        if payload.kn_id in self.objects:
            raise ValueError("KN ID must never be reused")
        if record_key(payload.anchor) in self.anchors:
            raise ValueError("anchoring source record already minted an identity")
        self.record(payload.anchor)
        self.anchors[record_key(payload.anchor)] = payload.kn_id
        item = Object(payload.kn_id, payload.anchor, event.event_id, event.event_id)
        self.objects[item.kn_id] = item
        self.revise(item, event.event_id)
        self.state_class(payload.kn_id, payload.entity_class, payload.anchor, event)

    def state_class(
        self, kn_id: str, entity_class: str, record: SourceKey | None, event: Event
    ) -> None:
        """Give an object a class with the evidence of one record or review."""
        statement = ClassStatement(event, kn_id, entity_class, record, event.sequence)
        self.classes.open(statement)
        self.changed_classes((statement.key,))

    def end_class(self, statement: ClassStatement, event: Event) -> None:
        self.classes.close(statement, event)
        self.changed_classes((statement.key,))

    def changed_classes(self, keys: Iterable[StatementKey]) -> None:
        if self.dirty is not None:
            self.dirty.classes.update(keys)

    def resolve(self, kn_id: str, before: int | None = None) -> tuple[str, ...]:
        """The objects that stand for a KN ID now, or did so right before a journal position."""
        if kn_id not in self.objects:
            raise ValueError("unknown KN ID")
        found = self.redirects.get(kn_id, (kn_id,))
        if before is None or found == (kn_id,):
            return found
        ended, pending = set[str](), [kn_id]
        while pending:
            item = self.objects[pending.pop()]
            if item.successors and item.succeeded_at < before:
                pending.extend(item.successors)
            else:
                ended.add(item.kn_id)
        return tuple(sorted(ended))

    def set_status(self, item: Object, value: str, event_id: str) -> None:
        item.state = value
        self.revise(item, event_id)

    def revise(self, item: Object, event_id: str) -> None:
        item.revision_event = event_id
        if self.dirty is not None:
            self.dirty.objects.add(item.kn_id)

    def redirect(self, item: Object, successors: tuple[str, ...], event: Event) -> None:
        item.successors, item.succeeded_at = successors, event.sequence
        for ancestor in tuple(self.redirect_sources.get(item.kn_id, ())):
            targets = (set(self.redirects[ancestor]) - {item.kn_id}).union(successors)
            self._set_redirect(ancestor, targets, event.event_id)
        self._set_redirect(item.kn_id, set(successors), event.event_id)

    def _set_redirect(self, key: str, targets: set[str], event_id: str) -> None:
        for previous in self.redirects.get(key, ()):
            self.redirect_sources[previous].remove(key)
        for target in targets:
            self.redirect_sources.setdefault(target, set()).add(key)
        self.redirects[key] = tuple(sorted(targets))
        self.revise(self.objects[key], event_id)
        if self.dirty is not None:
            self.dirty.redirects.add(key)

    def links(self, record: SourceKey) -> list[Holding]:
        """Current and closed links of one source record, in journal order."""
        return [self.holdings[key] for key in self.record_links.get(record_key(record), ())]

    def record_link(self, record: SourceKey, before: int | None = None) -> Holding | None:
        """The link active at the current head or immediately before a journal position."""
        for holding in self.links(record):
            active = holding.ended_event is None if before is None else holding.was_active(before)
            if active:
                return holding
        return None

    def link_owner(self, record: SourceKey, before: int | None = None) -> str | None:
        holding = self.record_link(record, before)
        if holding is None:
            return None
        return holding.kn_id if before is None else holding.owner_before(before)

    def identifiers(self, namespace: str, value: str) -> list[Holding]:
        """Every recorded validity interval of one identifier, in journal order."""
        return [self.holdings[key] for key in self.identifier_keys.get((namespace, value), ())]

    def pending_match(self) -> Event | None:
        """The latest match while any of its recorded follow-up events is missing."""
        entry = self.last_match
        if entry is None or not isinstance(match := entry.payload, Match):
            return None
        complete = len(self.events) >= entry.sequence + match.trace.followup_count
        return None if complete else entry

    def owned(self, kn_id: str) -> dict[str, Holding]:
        return {key: self.holdings[key] for key in self.owner_keys.get(kn_id, ())}

    def _hold(self, event: Event, kn_id: str) -> None:
        key = event.event_id
        self.holdings[key] = Holding(event, kn_id)
        self.owner_keys.setdefault(kn_id, {})[key] = None
        if self.dirty is not None:
            self.dirty.holdings.add(key)

    def end(self, holding: Holding, event: Event) -> None:
        key = holding.event.event_id
        del self.owner_keys[holding.kn_id][key]
        holding.ended_event = event.event_id
        holding.ended_sequence = event.sequence
        if self.dirty is not None:
            self.dirty.holdings.add(key)

    def transfer(self, holding: Holding, target: str, event: Event) -> None:
        key = holding.event.event_id
        del self.owner_keys[holding.kn_id][key]
        self.owner_keys.setdefault(target, {})[key] = None
        if isinstance(holding.event.payload, Link):
            holding.prior_owners.append((event.sequence, holding.kn_id))
        holding.kn_id = target
        if self.dirty is not None:
            self.dirty.holdings.add(key)

    def apply(self, event: Event) -> None:
        previous = self.events[-1] if self.events else None
        if event.sequence != len(self.events) + 1 or event.previous != (
            previous.event_id if previous else None
        ):
            raise ValueError("identity journal sequence or predecessor mismatch")
        payload = event.payload
        if isinstance(payload, Mint):
            self.mint(payload, event)
        elif isinstance(payload, Link):
            self._link(payload, event)
        elif isinstance(payload, ClassStated):
            self._class_stated(payload, event)
        elif isinstance(payload, Identifier):
            self._identifier(payload, event)
        elif isinstance(payload, Attribute):
            self.active(payload.kn_id)
            if payload.record.record_id not in self.records:
                raise ValueError("attribute must cite a known source record")
            self._hold(event, payload.kn_id)
            self.attributes.add(event.event_id, payload)
        else:
            self._other(event)
        self.events.append(event)
        if event.decision_ref is not None:
            self.decided.append(event)
            if event.decision_ref.startswith(REVIEW_REF):
                self.reviewed.append(event)
            elif event.decision_ref.startswith(QUEUE_REF):
                self._answer(payload)

    def _answer(self, payload: object) -> None:
        """A decision links the record of its latest match, or records what that match observed."""
        if isinstance(payload, Link | Attribute):
            match_id = self.record_matches.get(record_key(payload.record))
            if match_id is not None:
                self.answered.add(match_id)

    def _other(self, event: Event) -> None:
        payload = event.payload
        if isinstance(payload, Version):
            record_version(self, payload, event)
        elif isinstance(payload, Match):
            self._match(payload, event)
        elif isinstance(payload, ChangeSet):
            record_change_set(self, payload, event)
        elif isinstance(payload, Seen):
            record_sighting(self, payload, event)
        else:
            from kn.identity.transitions import transition

            transition(self, event)

    def saw(self, record: SourceKey, observed_at: datetime) -> None:
        """Older observations remain history without reducing `last_seen`."""
        key = record.record_id
        previous = self.last_seen.get(key)
        if previous is None or observed_at > previous:
            self.last_seen[key] = observed_at
            if self.dirty is not None:
                self.dirty.records.add(key)

    def _link(self, payload: Link, event: Event) -> None:
        self.active(payload.kn_id)
        if any(item.ended_event is None for item in self.links(payload.record)):
            raise ValueError("source record already has an active link")
        if payload.match_id is not None:
            match = self.matches.get(payload.match_id)
            if match is None or match.record != payload.record:
                raise ValueError("link requires a matching stored decision")
            check_match_link(payload, match, self.objects[payload.kn_id].anchor)
        self.record(payload.record)
        self._hold(event, payload.kn_id)
        self.record_links.setdefault(record_key(payload.record), []).append(event.event_id)

    def _class_stated(self, payload: ClassStated, event: Event) -> None:
        if self.link_owner(payload.record) != self.active(payload.kn_id).kn_id:
            raise ValueError("a class statement requires the active link of its record")
        if self.classes.states(payload.record, payload.kn_id, payload.entity_class):
            raise ValueError("the record already states this class of the object")
        self.state_class(payload.kn_id, payload.entity_class, payload.record, event)

    def _identifier(self, payload: Identifier, event: Event) -> None:
        self.active(payload.kn_id)
        key = (payload.namespace, payload.value)
        for holding in self.identifiers(*key):
            other = holding.event.payload
            assert isinstance(other, Identifier)
            if not same_issuer(payload.namespace, other.issuer, payload.issuer):
                continue
            if (other.valid_to is None or payload.valid_from < other.valid_to) and (
                payload.valid_to is None or other.valid_from < payload.valid_to
            ):
                raise ValueError("identifier validity overlaps in its namespace")
        self._hold(event, payload.kn_id)
        self.identifier_keys.setdefault(key, []).append(event.event_id)

    def _match(self, payload: Match, event: Event) -> None:
        check_match(payload, self.active)
        self.record(payload.record)
        self.matches[event.event_id] = payload
        self.record_matches[record_key(payload.record)] = event.event_id
        self.requests[payload.trace.request_digest] = event
        self.last_match = event


def is_review(event: Event) -> bool:
    """Whether the event is a match that a person has to decide."""
    return isinstance(event.payload, Match) and event.payload.decision == "review"


def is_left_out(event: Event) -> bool:
    """Whether the event is a match that kept a record out of a load."""
    return isinstance(event.payload, Match) and event.payload.decision == "left_out"


def replay(events: Iterable[Event], *, track_after: int | None = None) -> State:
    state = State()
    for event in events:
        if track_after is not None and event.sequence == track_after + 1:
            state.dirty = ChangedRows()
        state.apply(event)
    return state
