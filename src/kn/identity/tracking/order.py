"""The declared order of one record's observations, whatever the order in which they arrive.

An observation is one fetch of a version: the one that recorded it, or a later one that saw it again.
Where the source states no version, seeing a page again says that its content holds at that time too,
so a sighting has a place of its own. A stated version keeps its place, however often it is seen.
"""

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Self

from kn.identity.model import Version
from kn.identity.state import State
from kn.identity.tracking.delivery import Ordering

_NUMERIC = re.compile(r"[0-9]+")

type Place = tuple[tuple[int | datetime, datetime, str], float]


@dataclass(frozen=True, slots=True)
class Observation:
    """One fetch of a version, by the event that recorded it."""

    event_id: str
    version_id: str
    version: Version
    fetch_id: str
    archive_record_id: str
    observed_at: datetime
    source_updated_at: datetime | None

    @classmethod
    def of(cls, version_id: str, version: Version) -> Self:
        return cls(
            version_id,
            version_id,
            version,
            version.fetch_id,
            version.archive_record_id,
            version.observed_at,
            version.source_updated_at,
        )

    @classmethod
    def recorded(cls, state: State, event_id: str) -> Self:
        """The observation that a version or sighting event recorded."""
        seen = state.seen.get(event_id)
        if seen is None:
            return cls.of(event_id, state.versions[event_id])
        return cls(
            event_id,
            seen.version_id,
            state.versions[seen.version_id],
            seen.fetch_id,
            seen.archive_record_id,
            seen.observed_at,
            seen.source_updated_at,
        )


def is_named(version: Version) -> bool:
    """Whether the source stated the version. Otherwise KN named it after its fetch."""
    return version.version != version.fetch_id


def order(item: Observation, ordering: Ordering) -> tuple[int | datetime, datetime, str]:
    """The declared order of observations; those that are equal here follow the journal.

    Version text orders only where the source declares an order for it. Otherwise it is a name that KN
    gave and says nothing about order.
    """
    version = item.version
    primary: int | datetime | None = item.observed_at
    if ordering == "version":
        primary = int(version.version) if _NUMERIC.fullmatch(version.version) else None
    elif ordering == "updated":
        primary = item.source_updated_at
    if primary is None:
        raise ValueError(f"record versions cannot be ordered by {ordering}")
    stated = version.version if ordering != "fetch" and is_named(version) else ""
    return primary, item.observed_at, stated


def newer(
    state: State,
    timeline: Sequence[Observation],
    item: Observation,
    ordering: Ordering,
    position: float = math.inf,
) -> int:
    """How many observations of a timeline come after this one.

    `position` is the journal position of the observation, which orders those that are equal otherwise.
    """
    place: Place = (order(item, ordering), position)
    count = 0
    for known in reversed(timeline):
        at: Place = (order(known, ordering), float(state.positions[known.event_id]))
        if at <= place:
            break
        count += 1
    return count
