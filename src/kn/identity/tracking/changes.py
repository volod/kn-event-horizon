"""Plan one delivery against a record's validated identity history, without writing.

A partial version compares stated fields with their previous claims. A complete set statement
supersedes that record's support for prior members absent from the new membership. A version that
arrives after a newer one confirms what a neighbor also states. It claims only what no newer version
states or what a newer one changes later (`kn.identity.tracking.fields`).
"""

import math
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import Literal

from kn.identity.events import Event, event
from kn.identity.journal import JournalDraft
from kn.identity.model import ChangeSet, FieldChange, Payload, Seen, Version
from kn.identity.state import PENDING_MATCH, State
from kn.identity.tracking.delivery import Delivery
from kn.identity.tracking.fields import classify, confirmed
from kn.identity.tracking.order import Ordered, current, newer, order
from kn.identity.tracking.slots import Baseline, Fields, baseline, change_sets

type Outcome = Literal["current", "history", "seen"]
REASON = "Partial-update tracking"


class UnlinkedRecord(ValueError):
    """A new delivery has no active link to give its claims an owner."""


@dataclass(frozen=True)
class Emptied:
    """The claim that empties a late value, and the scheduled one that both come before, if any."""

    change: FieldChange
    owner: str
    claim: Baseline
    following: Baseline | None


@dataclass(frozen=True)
class Tracked:
    kn_id: str
    version_id: str
    change_set_id: str | None
    # A version is `history` when it arrives after a newer one.
    outcome: Outcome
    # What each field of the version changes or confirms.
    changes: tuple[FieldChange, ...] = ()
    baseline: Fields = field(default_factory=Fields)
    # The versions that empty a late value.
    emptying: Mapping[str, Version] = field(default_factory=dict)
    # The claims that empty late values and that this version empties or changes later.
    emptied: tuple[Emptied, ...] = ()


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


def prepare(
    locked: JournalDraft, delivery: Delivery, *, actor: str
) -> tuple[Tracked, tuple[Event, ...]]:
    """The outcome and the events still to append; a retried delivery appends nothing new."""
    state = locked.state
    known = _known_version(state, delivery)
    position = _recorded_delivery(state, delivery, known)
    pending = state.pending_match() is not None
    if pending and position is None:
        raise ValueError(PENDING_MATCH)
    kn_id, parent_link_id = _owner(state, delivery, position)
    planner = _Planner(locked, delivery, kn_id, actor)
    if known is not None:
        tracked, events = planner.repeat(known)
        if pending and events:
            raise ValueError(PENDING_MATCH)
        return tracked, events
    incoming = delivery.version_payload(parent_link_id=parent_link_id)
    head = current(state, delivery.record, delivery.ordering)
    if (
        head is not None
        and delivery.version is None
        and state.versions[head].content_digest == incoming.content_digest
        and not order(incoming, delivery.ordering) < order(state.versions[head], delivery.ordering)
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

    def _changes(self, known: Fields, version: Version, later: Ordered) -> tuple[FieldChange, ...]:
        empty = {item.field_id for item in self.delivery.statements if item.value is None}
        return classify(known, version.field_hashes, empty, later)

    def new(self, incoming: Version) -> tuple[Tracked, tuple[Event, ...]]:
        version = self._events(incoming)[0]
        return self._recorded(incoming, version.event_id, math.inf, (incoming,))

    def finish(self, version_id: str) -> tuple[Tracked, tuple[Event, ...]]:
        """An interrupted write recorded the version but not yet its change set."""
        version = self.state.versions[version_id]
        return self._recorded(version, version_id, self.state.positions[version_id], ())

    def _recorded(
        self, version: Version, version_id: str, position: float, pending: tuple[Payload, ...]
    ) -> tuple[Tracked, tuple[Event, ...]]:
        known = baseline(self.state, self.delivery.record)
        later = newer(self.state, version, self.delivery.ordering, position)
        changes = self._changes(known, version, later)
        events = self._events(*pending, ChangeSet(version_id=version_id, changes=changes))
        return self._tracked(version_id, events[-1].event_id, bool(later), changes, known), events

    def _tracked(
        self,
        version_id: str,
        change_set_id: str,
        late: bool,
        changes: tuple[FieldChange, ...],
        known: Fields,
        emptied: tuple[Emptied, ...] = (),
    ) -> Tracked:
        named = {change.emptied_by for change in changes} | {
            item.claim.version_id for item in emptied
        }
        outcome: Outcome = "history" if late else "current"
        return Tracked(
            self.kn_id,
            version_id,
            change_set_id,
            outcome,
            changes,
            known,
            {key: self.state.versions[key] for key in named if key is not None},
            emptied,
        )

    def _emptied(self, version_id: str) -> Iterator[Emptied]:
        """The emptied claims that name a recorded version and that late versions made."""
        state, record = self.state, self.delivery.record
        for key in change_sets(state, record):
            for change in state.changes[key].changes:
                if change.emptied_by is None or version_id not in {
                    change.emptied_by,
                    change.compared_with,
                }:
                    continue
                known = baseline(state, record, state.positions[key] + 1)
                claim, following = known.previous(change), known.following(change)
                assert claim is not None
                at = state.positions[state.changes[key].version_id]
                yield Emptied(change, _owner(state, self.delivery, at)[0], claim, following)

    def seen(self, version_id: str) -> tuple[Tracked, tuple[Event, ...]]:
        """A sighting confirms the claims that its version made or confirmed itself.

        A newer version can have replaced them, which changes nothing about what the source repeats. A
        retried sighting is judged as of its journal position, so it confirms the same claims.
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
        known = baseline(self.state, delivery.record, at)
        changes = confirmed(known, version_id, self.state.versions[version_id])
        return Tracked(self.kn_id, version_id, None, "seen", changes, known), events

    def repeat(self, version_id: str) -> tuple[Tracked, tuple[Event, ...]]:
        state, record = self.state, self.delivery.record
        stored = state.versions[version_id]
        if stored.field_hashes != self.delivery.field_hashes:
            raise ValueError("a source version was delivered again with different content")
        if stored.fetch_id != self.delivery.fetch_id:
            return self.seen(version_id)
        change_set = state.version_changes.get(version_id)
        if change_set is None:
            return self.finish(version_id)
        at = state.positions[change_set]
        late = bool(newer(state, stored, self.delivery.ordering, state.positions[version_id], at))
        changes = state.changes[change_set].changes
        known, emptied = baseline(state, record, at), tuple(self._emptied(version_id))
        return self._tracked(version_id, change_set, late, changes, known, emptied), ()
