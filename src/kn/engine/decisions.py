"""Whether the recorded match of an observation still holds when a load meets it again."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field

from kn.engine.identity_reviews import is_answered
from kn.engine.mapping.model import MappedRecord
from kn.identity.events import Event
from kn.identity.model import Match, MatchRoute
from kn.identity.profiles import Profile
from kn.identity.state import State, is_left_out, is_review
from kn.identity.tracking.changes import delivery_position


@dataclass(frozen=True, slots=True)
class LeftOut:
    """A record whose object takes no records, or not of the class that the record states."""

    item: MappedRecord
    reason: MatchRoute

    @property
    def rule(self) -> str:
        return f"object_{self.reason}"


@dataclass(frozen=True, slots=True)
class Recorded:
    """The records of one load by their identity request, and how it treats a left-out one."""

    # A rebuild repeats what the journal says. Any other load asks again.
    restoring: bool
    items: dict[str, list[MappedRecord]] = field(default_factory=dict)

    @classmethod
    def of(
        cls, groups: Sequence[tuple[Profile, Sequence[MappedRecord]]], *, restoring: bool
    ) -> "Recorded":
        result = cls(restoring)
        for profile, records in groups:
            for item in records:
                key = item.observation.fingerprint(profile.digest)
                result.items.setdefault(key, []).append(item)
        return result

    def holds(self, state: State, entry: Event) -> bool:
        """Whether a load follows this match, instead of resolving its observation again.

        A match of an interrupted load no longer holds when its object was retired before the
        claims were tracked: the link is closed, and nothing would own them.
        """
        if entry is state.pending_match():
            return True
        if is_left_out(entry):
            return self.restoring
        if is_review(entry) and not is_answered(state, entry):
            return False
        match = entry.payload
        assert isinstance(match, Match)
        return state.record_link(match.record) is not None or all(
            is_tracked(state, item) for item in self.items[match.trace.request_digest]
        )

    def left_out(self, state: State) -> dict[int, LeftOut]:
        """The records to leave out, by identity. A delivery that the journal has is repeated."""
        return {
            id(item): LeftOut(item, match.trace.route)
            for match, items in self._matches(state)
            for item in items
            if match.decision == "left_out" and not is_tracked(state, item)
        }

    def _matches(self, state: State) -> Iterator[tuple[Match, list[MappedRecord]]]:
        for key, items in self.items.items():
            match = state.requests[key].payload
            assert isinstance(match, Match)
            yield match, items


def is_tracked(state: State, item: MappedRecord) -> bool:
    return delivery_position(state, item.delivery) is not None
