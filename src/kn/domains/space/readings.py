"""The readings that one source record states in one observation table.

A reading is what the record states now. A changed value corrects it, because an unknown revision
kind is a correction. A `scheduled` change starts another reading and keeps the one before it, as the
selection at a valid time does. A later correction reaches every reading that had the old value, and
one that adds a value reaches all of them. A source that reports a time series gives each reading its
own record.

Everything is decided by the declared order of the versions, so a late one gives the same readings as
an arrival in order, also when it only repeats what a newer one states.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from itertools import pairwise
from typing import Self

from kn.evidence.model import Claim
from kn.evidence.supersession import SCHEDULED, followers, kind
from kn.evidence.withdrawn import WithdrawnClaim

type Held = Claim | WithdrawnClaim


@dataclass(frozen=True)
class Reading:
    """The claims of one reading. `timed` is the one whose times tell when the reading is valid.

    `withdrawn` names the fields that only a withdrawn page stated. Such a reading has no row, because
    the rest of it says something else.
    """

    claims: tuple[Claim, ...]
    timed: Claim | None
    withdrawn: frozenset[str] = frozenset()


def readings(
    claims: Iterable[Claim], withdrawn: Iterable[WithdrawnClaim], since: Callable[[Held], int]
) -> list[Reading]:
    """The current claims of each reading, oldest first.

    `since` gives the position, in the declared order, of the version that first states a claim. A
    reading that is withdrawn as a whole is left out.
    """
    # A claim that renews a withdrawn one holds its place, so it comes last.
    items: list[Held] = [*withdrawn, *claims]
    if not items:
        return []
    places = _Places.of(items, since)
    changes = [*sorted({*places.starts.values()}), places.end]
    found = (places.reading(change, following) for change, following in pairwise(changes))
    return [item for item in found if item is not None]


@dataclass(frozen=True)
class _Places:
    """What holds each place of a record, by the positions of its versions.

    `stated` is the version that stated a place first. The place holds from `starts` until `ends`.
    """

    held: Mapping[str, Held]
    stated: Mapping[str, int]
    starts: Mapping[str, int]
    ends: Mapping[str, int]
    # After every version.
    end: int

    @classmethod
    def of(cls, items: Iterable[Held], since: Callable[[Held], int]) -> Self:
        held = {item.place: item for item in items}
        stated = _stated(items, since)
        end = max(stated.values()) + 1
        pairs = [pair for pair in followers(items) if held.keys() >= {*pair}]
        starts = _starts(held, {second: first for first, second in pairs}, stated)
        ends = dict.fromkeys(held, end)
        for first, second in pairs:
            ends[first] = min(ends[first], starts[second])
        return cls(held, stated, starts, ends, end)

    def reading(self, change: int, following: int) -> Reading | None:
        """The reading that one change starts and the following one ends."""
        parts = {
            place: item
            for place, item in self.held.items()
            if self.starts[place] <= change < self.ends[place]
        }
        current = {place: item for place, item in parts.items() if isinstance(item, Claim)}
        if not current:
            return None
        withdrawn = {item.field_id for place, item in parts.items() if place not in current}
        own = [item for place, item in current.items() if self.stated[place] < following]
        return Reading(tuple(current.values()), self._timed(own), frozenset(withdrawn))

    def _timed(self, claims: Iterable[Claim]) -> Claim | None:
        """The claim of the newest version that states when its values are valid.

        One claim gives both ends, because the end of one statement does not fit the start of another.
        A version after the next scheduled change describes that change, so its times are not asked.
        """
        timed = [
            item for item in claims if item.valid_from is not None or item.valid_to is not None
        ]
        return max(timed, key=lambda item: (self.stated[item.place], item.key), default=None)


def _stated(items: Iterable[Held], since: Callable[[Held], int]) -> dict[str, int]:
    """The position of the version that first stated each place, also when a later one renews it."""
    stated: dict[str, int] = {}
    for item in items:
        position = since(item)
        stated[item.place] = min(position, stated.get(item.place, position))
    return stated


def _starts(
    held: Mapping[str, Held], before: Mapping[str, str], stated: Mapping[str, int]
) -> dict[str, int]:
    """The position of the version from which each place holds.

    A scheduled change holds from its own version, a correction from that of the value it corrects.
    What the first version states schedules nothing, because nothing stands before it.
    """
    first = min(stated.values())
    starts: dict[str, int] = {}
    for start in held:
        path: list[str] = []
        place: str | None = start
        while place is not None and place not in starts:
            path.append(place)
            place = None if kind(held[place]) == SCHEDULED else before.get(place)
        since = first if place is None else starts[place]
        for key in reversed(path):
            since = stated[key] if kind(held[key]) == SCHEDULED else since
            starts[key] = since
    return starts
