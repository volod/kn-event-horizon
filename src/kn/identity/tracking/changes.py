"""Plan one delivery against a record's validated identity history, without writing.

A partial version compares stated fields with their previous claims. A complete set statement
supersedes that record's support for prior members absent from the new membership.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from kn.identity.events import Event, event
from kn.identity.journal import JournalDraft
from kn.identity.model import ChangeSet, FieldChange, Payload, Seen, SourceKey, Version
from kn.identity.state import PENDING_MATCH, State
from kn.identity.tracking.delivery import Delivery, Ordering
from kn.identity.tracking.fields import Fields, baseline, classify

type Outcome = Literal["current", "history", "seen"]
REASON = "Partial-update tracking"
_NUMERIC = re.compile(r"[0-9]+")


class UnlinkedRecord(ValueError):
    """A new delivery has no active link to give its claims an owner."""


@dataclass(frozen=True)
class Tracked:
    kn_id: str
    version_id: str
    change_set_id: str | None
    outcome: Outcome
    # Fields that create claims or confirmations; empty for a version kept as history.
    changes: tuple[FieldChange, ...] = ()
    baseline: Fields = field(default_factory=Fields)


def _owner(state: State, delivery: Delivery, before: int | None) -> tuple[str, str | None]:
    """Return the claim owner and the parent link used for a fragment, if any."""
    if before is not None:
        recorded = state.events[before - 1].payload
        if isinstance(recorded, Version) and recorded.parent_link_id is not None:
            parent = state.holdings[recorded.parent_link_id]
            return parent.owner_before(before), recorded.parent_link_id
    if (kn_id := state.link_owner(delivery.record, before)) is not None:
        return kn_id, None
    if delivery.parent is not None:
        holding = state.record_link(delivery.parent, before)
        if holding is not None:
            kn_id = holding.kn_id if before is None else holding.owner_before(before)
            return kn_id, holding.event.event_id
    raise UnlinkedRecord("link the record or its parent record before tracking its changes")


def order(version: Version, ordering: Ordering) -> tuple[int | datetime, datetime, str]:
    """The declared order of one record's versions; versions that are equal here follow the journal.

    Version text orders only where the source declares an order for it. Under `fetch` ordering it is
    a name that KN gave, a fetch ID or a digest, and says nothing about order.
    """
    primary: int | datetime | None = version.observed_at
    if ordering == "version":
        primary = int(version.version) if _NUMERIC.fullmatch(version.version) else None
    elif ordering == "updated":
        primary = version.source_updated_at
    if primary is None:
        raise ValueError(f"record versions cannot be ordered by {ordering}")
    named = ordering == "fetch" or version.version == version.fetch_id
    stated = "" if named else version.version
    return primary, version.observed_at, stated


def current(
    state: State, record: SourceKey, ordering: Ordering, at: int | None = None
) -> str | None:
    """The record's latest version, as of a journal sequence when one is given.

    Of versions that the declared order leaves equal, the last one journaled is the latest.
    """
    versions = [
        key
        for key in state.record_versions.get(record.record_id, ())
        if at is None or state.positions[key] < at
    ]
    return max(
        versions,
        key=lambda key: (order(state.versions[key], ordering), state.positions[key]),
        default=None,
    )


def prepare(
    locked: JournalDraft, delivery: Delivery, *, actor: str
) -> tuple[Tracked, tuple[Event, ...]]:
    """The outcome and the events still to append; a retried delivery appends nothing new."""
    state = locked.state
    record = delivery.record
    known = _known_version(state, delivery)
    position = _recorded_delivery(state, delivery, known)
    pending = state.pending_match() is not None
    if pending and position is None:
        raise ValueError(PENDING_MATCH)
    kn_id, parent_link_id = _owner(state, delivery, position)
    head = current(state, record, delivery.ordering)
    planner = _Planner(locked, delivery, kn_id, actor)
    if known is not None:
        tracked, events = planner.repeat(known, head)
        if pending and events:
            raise ValueError(PENDING_MATCH)
        return tracked, events
    incoming = delivery.version_payload(parent_link_id=parent_link_id)
    if head is not None and order(incoming, delivery.ordering) < order(
        state.versions[head], delivery.ordering
    ):
        return planner.history(incoming)
    if (
        head is not None
        and delivery.version is None
        and state.versions[head].content_digest == incoming.content_digest
    ):
        return planner.seen(head)
    return planner.new(incoming)


def delivery_position(state: State, delivery: Delivery) -> int | None:
    """The original journal position of a repeated capture, including sightings."""
    return _recorded_delivery(state, delivery, _known_version(state, delivery))


def _known_version(state: State, delivery: Delivery) -> str | None:
    record = delivery.record
    known = state.version_keys.get((record.source, record.key, delivery.version_text))
    return _sighted(state, delivery) if known is None and delivery.version is None else known


def _recorded_delivery(state: State, delivery: Delivery, version_id: str | None) -> int | None:
    if version_id is None:
        return None
    if state.versions[version_id].fetch_id == delivery.fetch_id:
        return state.positions[version_id]
    return state.sightings.get((version_id, delivery.fetch_id))


def _sighted(state: State, delivery: Delivery) -> str | None:
    """A fetch that was recorded as a sighting of an identical version."""
    for version_id in state.record_versions.get(delivery.record.record_id, ()):
        if (version_id, delivery.fetch_id) in state.sightings:
            return version_id
    return None


class _Planner:
    def __init__(self, locked: JournalDraft, delivery: Delivery, kn_id: str, actor: str) -> None:
        self.state = locked.state
        self.last = locked.head
        self.delivery = delivery
        self.kn_id = kn_id
        self.actor = actor

    def _events(self, *payloads: Payload) -> tuple[Event, ...]:
        """Chain new events after the journal head without appending them."""
        result: list[Event] = []
        for payload in payloads:
            result.append(
                event(
                    payload,
                    previous=result[-1] if result else self.last,
                    occurred_at=self.delivery.fetched_at,
                    actor=self.actor,
                    reason=REASON,
                    evidence=self.delivery.archive_record_id,
                )
            )
        return tuple(result)

    def _changes(self, known: Fields, version: Version) -> tuple[FieldChange, ...]:
        empty = {item.field_id for item in self.delivery.statements if item.value is None}
        return classify(known, version.field_hashes, empty)

    def history(self, incoming: Version) -> tuple[Tracked, tuple[Event, ...]]:
        events = self._events(incoming)
        return Tracked(self.kn_id, events[0].event_id, None, "history"), events

    def new(self, incoming: Version) -> tuple[Tracked, tuple[Event, ...]]:
        known = baseline(self.state, self.delivery.record)
        changes = self._changes(known, incoming)
        version = self._events(incoming)[0]
        events = self._events(incoming, ChangeSet(version_id=version.event_id, changes=changes))
        tracked = Tracked(
            self.kn_id, version.event_id, events[1].event_id, "current", changes, known
        )
        return tracked, events

    def finish(self, version_id: str) -> tuple[Tracked, tuple[Event, ...]]:
        """An interrupted write recorded the current version but not yet its change set."""
        known = baseline(self.state, self.delivery.record)
        changes = self._changes(known, self.state.versions[version_id])
        events = self._events(ChangeSet(version_id=version_id, changes=changes))
        tracked = Tracked(self.kn_id, version_id, events[0].event_id, "current", changes, known)
        return tracked, events

    def seen(self, version_id: str) -> tuple[Tracked, tuple[Event, ...]]:
        """A sighting confirms the then-current version's claims; an older one only adds time.

        A retried sighting is judged as of its journal position, so it confirms the same claims.
        """
        delivery = self.delivery
        events: tuple[Event, ...] = ()
        at = self.state.sightings.get((version_id, delivery.fetch_id))
        if at is None:
            payload = Seen(
                version_id=version_id,
                fetch_id=delivery.fetch_id,
                archive_record_id=delivery.archive_record_id,
                observed_at=delivery.fetched_at,
            )
            events = self._events(payload)
        head = current(self.state, delivery.record, delivery.ordering, at)
        change_set = self.state.version_changes.get(version_id)
        if (
            version_id != head
            or change_set is None
            or (at is not None and self.state.positions[change_set] > at)
        ):
            return Tracked(self.kn_id, version_id, None, "seen"), events
        known = baseline(self.state, delivery.record, at)
        changes = self._changes(known, self.state.versions[version_id])
        return Tracked(self.kn_id, version_id, None, "seen", changes, known), events

    def repeat(self, version_id: str, head: str | None) -> tuple[Tracked, tuple[Event, ...]]:
        stored = self.state.versions[version_id]
        if stored.field_hashes != self.delivery.field_hashes:
            raise ValueError("a source version was delivered again with different content")
        if stored.fetch_id != self.delivery.fetch_id:
            return self.seen(version_id)
        change_set = self.state.version_changes.get(version_id)
        if change_set is not None:
            changes = self.state.changes[change_set].changes
            known = baseline(self.state, self.delivery.record, self.state.positions[change_set])
            return Tracked(self.kn_id, version_id, change_set, "current", changes, known), ()
        if version_id == head:
            return self.finish(version_id)
        return Tracked(self.kn_id, version_id, None, "history"), ()
