"""Plan one delivery against a record's validated identity history, without writing.

A partial version compares stated fields with their previous claims. A complete set statement
supersedes that record's support for prior members absent from the new membership. A version that
arrives after a newer one gets the claims that it would have in an arrival in order
(`kn.identity.tracking.slots`).
"""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Literal

from kn.identity.events import Event, event
from kn.identity.journal import JournalDraft
from kn.identity.model import ChangeSet, FieldChange, Payload, Seen, Version
from kn.identity.state import PENDING_MATCH, State
from kn.identity.tracking.delivery import Delivery
from kn.identity.tracking.fields import classify, confirmed, outdated
from kn.identity.tracking.late import Later, claim_owner, later_claims
from kn.identity.tracking.order import Observation, is_named, newer
from kn.identity.tracking.slots import Fields, Made, SlotKey, baseline

type Outcome = Literal["current", "history", "seen"]
# Whether the evidence of the newer observations that repeat a value around a late one is stored.
type Restatable = Callable[[Fields, SlotKey, Made], bool]
REASON = "Partial-update tracking"


@dataclass(frozen=True)
class Tracked:
    kn_id: str
    version_id: str
    change_set_id: str | None
    # A version is `history` when it arrives after a newer one.
    outcome: Outcome
    # This observation. A sighting of a stated version stands for the version.
    item: Observation
    # What each field of the version changes or confirms.
    changes: tuple[FieldChange, ...] = ()
    baseline: Fields = field(default_factory=Fields)
    # The observation that follows this one in the declared order, when it arrived earlier.
    before: str | None = None
    # The late claims that arrived after this observation and changed what it states.
    later: tuple[Later, ...] = ()


def prepare(
    locked: JournalDraft,
    delivery: Delivery,
    *,
    actor: str,
    restatable: Restatable = lambda *_: True,
) -> tuple[Tracked, tuple[Event, ...]]:
    """The outcome and the events still to append; a retried delivery appends nothing new."""
    state = locked.state
    known = _known_version(state, delivery)
    position = _recorded_delivery(state, delivery, known)
    pending = state.pending_match() is not None
    if pending and position is None:
        raise ValueError(PENDING_MATCH)
    kn_id, parent_link_id = claim_owner(state, delivery, position)
    planner = _Planner(locked, delivery, kn_id, actor, restatable)
    if known is not None:
        tracked, events = planner.repeat(known)
        if pending and events:
            raise ValueError(PENDING_MATCH)
        return tracked, events
    return planner.new(delivery.version_payload(parent_link_id=parent_link_id))


def delivery_position(state: State, delivery: Delivery) -> int | None:
    """The original journal position of a repeated capture, including sightings."""
    return _recorded_delivery(state, delivery, _known_version(state, delivery))


def version_position(state: State, delivery: Delivery) -> int | None:
    """Where the journal recorded the version that a delivery states, also when another capture did.

    One version has one content, so its references name the objects that stood there then.
    """
    known = _known_version(state, delivery)
    return None if known is None else state.positions[known]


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
    def __init__(
        self,
        locked: JournalDraft,
        delivery: Delivery,
        kn_id: str,
        actor: str,
        restatable: Restatable,
    ) -> None:
        self.state = locked.state
        self.last = locked.head
        self.delivery = delivery
        self.kn_id = kn_id
        self.actor = actor
        self.restatable = restatable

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

    def new(self, incoming: Version) -> tuple[Tracked, tuple[Event, ...]]:
        """A new version, or a sighting when the page before it in the declared order is the same."""
        known = baseline(self.state, self.delivery.record)
        version = self._events(incoming)[0]
        item = Observation.of(version.event_id, incoming)
        count = newer(self.state, known.timeline, item, self.delivery.ordering)
        place = len(known.timeline) - count
        before = known.timeline[place].event_id if count else None
        older = known.timeline[place - 1] if place else None
        if (
            older is not None
            and not is_named(incoming)
            and not is_named(older.version)
            and older.version.content_digest == incoming.content_digest
        ):
            return self._seen(older.version_id, known, before)
        return self._recorded(item, known, before, (incoming,))

    def finish(self, version_id: str) -> tuple[Tracked, tuple[Event, ...]]:
        """An interrupted write recorded the version but not yet its change set."""
        known = baseline(self.state, self.delivery.record)
        item = Observation.recorded(self.state, version_id)
        position = self.state.positions[version_id]
        count = newer(self.state, known.timeline, item, self.delivery.ordering, position)
        before = known.timeline[-count].event_id if count else None
        return self._recorded(item, known, before, ())

    def _recorded(
        self, item: Observation, known: Fields, before: str | None, pending: tuple[Payload, ...]
    ) -> tuple[Tracked, tuple[Event, ...]]:
        changes = self._placed(item, known, classify(known, item.version, before), before)
        made = ChangeSet(version_id=item.version_id, changes=changes, before=before)
        events = self._events(*pending, made)
        return self._tracked(item, events[-1].event_id, made, known), events

    def _placed(
        self,
        item: Observation,
        known: Fields,
        changes: tuple[FieldChange, ...],
        before: str | None,
    ) -> tuple[FieldChange, ...]:
        """The changes without the fields whose newer repeats have lost their evidence.

        A withdrawal can remove the page that repeats a value. Nothing can then state that value again
        after a late one, which would wrongly become the current one.
        """
        lost = {
            change.field_id
            for change in changes
            if change.restated_by
            and not self.restatable(known, change.slot, known.made(change, "", item, before))
        }
        kept = [change for change in changes if change.field_id not in lost]
        kept += [outdated(entry) for entry in item.version.field_hashes if entry.field_id in lost]
        return tuple(sorted(kept, key=lambda change: change.field_id))

    def _tracked(
        self, item: Observation, change_set_id: str, made: ChangeSet, known: Fields
    ) -> Tracked:
        outcome: Outcome = "current" if made.before is None else "history"
        return Tracked(
            self.kn_id,
            item.version_id,
            change_set_id,
            outcome,
            item,
            made.changes,
            known,
            made.before,
        )

    def _seen(
        self, version_id: str, known: Fields, before: str | None = None
    ) -> tuple[Tracked, tuple[Event, ...]]:
        """A sighting confirms the claims that hold at its place.

        A stated version keeps its own place. A newer version can have replaced its claims, which
        changes nothing about what the source repeats.
        """
        delivery = self.delivery
        payload = Seen(
            version_id=version_id,
            fetch_id=delivery.fetch_id,
            archive_record_id=delivery.archive_record_id,
            observed_at=delivery.fetched_at,
            source_updated_at=delivery.source_updated_at,
            before=before,
        )
        events = self._events(payload)
        return self._sighting(events[0].event_id, payload, known), events

    def _sighting(self, event_id: str, payload: Seen, known: Fields) -> Tracked:
        version = self.state.versions[payload.version_id]
        item = Observation.of(payload.version_id, version)
        if not is_named(version):
            item = Observation(
                event_id,
                payload.version_id,
                version,
                payload.fetch_id,
                payload.archive_record_id,
                payload.observed_at,
                payload.source_updated_at,
            )
            known.observe(item, payload.before)
        changes = confirmed(known, version, item.event_id)
        return Tracked(self.kn_id, payload.version_id, None, "seen", item, changes, known)

    def repeat(self, version_id: str) -> tuple[Tracked, tuple[Event, ...]]:
        """A delivery that the journal knows, judged as of its position there."""
        state, record = self.state, self.delivery.record
        stored = state.versions[version_id]
        if stored.field_hashes != self.delivery.field_hashes:
            raise ValueError("a source version was delivered again with different content")
        if stored.fetch_id != self.delivery.fetch_id:
            at = state.sightings.get((version_id, self.delivery.fetch_id))
            if at is None:
                return self._seen(version_id, baseline(state, record))
            seen = state.events[at - 1]
            assert isinstance(seen.payload, Seen)
            tracked = self._sighting(seen.event_id, seen.payload, baseline(state, record, at))
            return self._followed(tracked, at), ()
        change_set = state.version_changes.get(version_id)
        if change_set is None:
            return self.finish(version_id)
        at = state.positions[change_set]
        known = baseline(state, record, at)
        item = Observation.of(version_id, stored)
        tracked = self._tracked(item, change_set, state.changes[change_set], known)
        return self._followed(tracked, at), ()

    def _followed(self, tracked: Tracked, position: int) -> Tracked:
        """With the late claims that arrived after the position.

        The change set of a late version writes them. A withdrawn page cannot replay, so the
        observations around it complete what is left.
        """
        if self.delivery.record.record_id not in self.state.restated:
            return tracked
        return replace(tracked, later=tuple(later_claims(self.state, self.delivery, position)))
