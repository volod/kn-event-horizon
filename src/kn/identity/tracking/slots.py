"""The claims of one record by field and set member, as its journaled change sets give them.

The claims of a slot stand in the declared order of the observations that state them, whatever the
order in which those arrived. A late version finds its place between two claims, or inside the span of
one claim that newer observations repeat. In that case the claim ends at the late one, and the first
of these observations states the reading again, as in an arrival in order.
"""

from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Self

from kn.identity.model import ChangeSet, FieldChange, SourceKey, Version
from kn.identity.state import State
from kn.identity.tracking.order import Observation, is_named
from kn.review.model import digest

# A removed member has no current reading hash. This baseline distinguishes its removal from
# any stated value so a later re-addition can supersede the removal, even with identical content.
REMOVED = digest({"removed": True})

# A field, with the key of a set member or none for a single value.
type SlotKey = tuple[str, str | None]


@dataclass(frozen=True)
class Baseline:
    """One claim of a field or set member, by its version and the change set that made it."""

    digest: str
    version_id: str
    change_set_id: str
    recorded_at: datetime
    # The first observation in the declared order that states the claim.
    since: str
    # Whether the change set of a late version made it for a newer observation.
    restated: bool = False


@dataclass(frozen=True)
class Repeats:
    """Newer observations that state one reading, up to the claim that follows."""

    digest: str
    items: tuple[Observation, ...]

    @property
    def first(self) -> Observation:
        return self.items[0]


@dataclass(frozen=True)
class Place:
    """Where a statement stands among the claims of its slot."""

    index: int = 0
    previous: Baseline | None = None
    following: Baseline | None = None
    # What states the reading before a late statement again, or an empty one after no value.
    repeats: tuple[Repeats, ...] = ()

    def repeated(self, reading: str | None) -> Baseline | None:
        """The claim beside the place that has this reading."""
        if self.previous is not None and self.previous.digest == reading:
            return self.previous
        after = None if self.repeats else self.following
        return after if after is not None and after.digest == reading else None


@dataclass(frozen=True)
class Made:
    """The claim of a change and those that state newer readings again after it."""

    place: Place
    claim: Baseline
    restated: tuple[tuple[Baseline, Repeats], ...]


def reading(version: Version, slot: SlotKey) -> str | None:
    """What a version states about a slot: its reading hash, a removal, or nothing."""
    stated = version.stated(slot[0])
    if stated is None:
        return None
    if stated.items is None:
        return stated.digest if slot[1] is None else None
    found = (item.digest for item in stated.items if item.item_key == slot[1])
    return next(found, REMOVED)


@dataclass
class Fields:
    """The claims of a record and its observations, each in the declared order."""

    slots: dict[str, dict[str | None, list[Baseline]]] = field(default_factory=dict)
    sets: set[str] = field(default_factory=set)
    timeline: list[Observation] = field(default_factory=list)
    # Fields of versions that have no effect.
    _outdated: set[tuple[str, str]] = field(default_factory=set)
    _places: dict[str, int] = field(default_factory=dict)

    def claims(self, slot: SlotKey) -> list[Baseline]:
        return self.slots.get(slot[0], {}).get(slot[1], [])

    def since(self, slot: SlotKey, version_id: str, change_set_id: str | None) -> int:
        """The position of the first observation that states a stored claim.

        A claim that renews a withdrawn one is not in the history. It has that of its own version.
        """
        made = (
            item.since
            for item in self.claims(slot)
            if (item.version_id, item.change_set_id) == (version_id, change_set_id)
        )
        return self._index().get(next(made, version_id), len(self.timeline))

    def latest(self, field_id: str) -> dict[str | None, Baseline]:
        return {key: claims[-1] for key, claims in self.slots.get(field_id, {}).items() if claims}

    def states(self, item: Observation, field_id: str) -> bool:
        """Whether an observation states a field with an effect on its claims."""
        outdated = (item.version_id, field_id) in self._outdated
        return not outdated and item.version.stated(field_id) is not None

    def split(self, before: str | None) -> tuple[list[Observation], list[Observation]]:
        """The observations before and after the place of a statement."""
        place = len(self.timeline) if before is None else self._index()[before]
        return self.timeline[:place], self.timeline[place:]

    def at(self, slot: SlotKey, event_id: str) -> Baseline | None:
        """The claim that an observation of the timeline states, if it states the slot."""
        index = self._index()
        if event_id not in index:
            return None
        held = [item for item in self.claims(slot) if index[item.since] <= index[event_id]]
        return held[-1] if held else None

    def place(self, slot: SlotKey, before: str | None) -> Place:
        """The place of a statement right before an observation, or after all of them."""
        claims = self.claims(slot)
        if before is None:
            return Place(len(claims), claims[-1] if claims else None)
        index = self._index()
        start = index[before]
        count = sum(index[item.since] < start for item in claims)
        following = claims[count] if count < len(claims) else None
        stop = len(self.timeline) if following is None else index[following.since]
        repeats = tuple(self._repeats(slot, start, stop))
        return Place(count, claims[count - 1] if count else None, following, repeats)

    def made(
        self, change: FieldChange, change_set_id: str, version: Observation, before: str | None
    ) -> Made:
        """The claims of a change that states another reading than the claim before it."""
        place = self.place(change.slot, before)
        if tuple(item.first.event_id for item in place.repeats) != change.restated_by:
            raise ValueError("a late change names other observations than those that repeat")
        at = version.observed_at
        if before is not None and place.previous is not None:
            # No claim is recorded before the one that it supersedes.
            at = max(at, place.previous.recorded_at)
        current = change.current_hash or REMOVED
        claim = Baseline(current, version.version_id, change_set_id, at, version.event_id)
        restated: list[tuple[Baseline, Repeats]] = []
        for item in place.repeats:
            first = item.first
            at = max(at, first.observed_at)
            again = Baseline(
                item.digest, first.version_id, change_set_id, at, first.event_id, restated=True
            )
            restated.append((again, item))
        return Made(place, claim, tuple(restated))

    def apply(self, change_set_id: str, made: ChangeSet, version: Observation) -> None:
        self._outdated.update(
            (made.version_id, item.field_id) for item in made.changes if item.change == "outdated"
        )
        for change in made.changes:
            if change.change in {"not_stated", "outdated"}:
                continue
            if change.change == "unchanged":
                self._reach(change.slot, version, made.before)
                continue
            found = self.made(change, change_set_id, version, made.before)
            claims = self.slots.setdefault(change.field_id, {}).setdefault(change.item_key, [])
            again = (item for item, _ in found.restated)
            claims[found.place.index : found.place.index] = [found.claim, *again]
        self._members(made, version)
        self.observe(version, made.before)

    def _members(self, made: ChangeSet, version: Observation) -> None:
        """The sets of a version. A late one repeats that a member is absent without a change."""
        changed = {item.slot for item in made.changes}
        for item in version.version.field_hashes:
            if item.items is None or not self.states(version, item.field_id):
                continue
            self.sets.add(item.field_id)
            for key in self.slots.get(item.field_id, {}):
                if made.before is not None and (item.field_id, key) not in changed:
                    self._reach((item.field_id, key), version, made.before)

    def observe(self, item: Observation, before: str | None) -> None:
        """Add an observation at its place."""
        place = len(self.timeline) if before is None else self._index()[before]
        self.timeline.insert(place, item)

    def _reach(self, slot: SlotKey, version: Observation, before: str | None) -> None:
        """Let the next claim start at a late version that states its reading earlier."""
        place = self.place(slot, before)
        claim = place.repeated(reading(version.version, slot))
        if claim is not None and claim is place.following:
            self.claims(slot)[place.index] = replace(claim, since=version.event_id)

    def _index(self) -> dict[str, int]:
        if len(self._places) != len(self.timeline):
            self._places = {item.event_id: at for at, item in enumerate(self.timeline)}
        return self._places

    def _repeats(self, slot: SlotKey, start: int, stop: int) -> Iterator[Repeats]:
        """Successive observations with one reading, among those that no later claim covers."""
        found: list[Observation] = []
        held = ""
        version_id, stated = "", None
        for item in self.timeline[start:stop]:
            if item.version_id != version_id:
                version_id = item.version_id
                stated = reading(item.version, slot) if self.states(item, slot[0]) else None
            if stated is None:
                continue
            if found and held != stated:
                yield Repeats(held, tuple(found))
                found = []
            held = stated
            found.append(item)
        if found:
            yield Repeats(held, tuple(found))


@dataclass
class History:
    """The tracking events of a record, applied in journal order."""

    state: State
    record: SourceKey
    known: Fields = field(default_factory=Fields)
    applied: int = 0

    @classmethod
    def until(cls, state: State, record: SourceKey, at: int | None = None) -> Self:
        """The history as of a journal position, or all of it."""
        result = cls(state, record)
        while (key := result.following()) is not None:
            if at is not None and state.positions[key] >= at:
                break
            result.advance()
        return result

    def following(self) -> str | None:
        """The next change set or sighting to apply."""
        events = self.state.tracked.get(self.record.record_id, ())
        return events[self.applied] if self.applied < len(events) else None

    def advance(self) -> None:
        key = self.following()
        assert key is not None
        self.applied += 1
        made = self.state.changes.get(key)
        if made is not None:
            version = Observation.recorded(self.state, made.version_id)
            self.known.apply(key, made, version)
        elif not is_named((seen := Observation.recorded(self.state, key)).version):
            self.known.observe(seen, self.state.seen[key].before)


def baseline(state: State, record: SourceKey, at: int | None = None) -> Fields:
    """The claims as of a journal position, including removals for re-additions."""
    return History.until(state, record, at).known
