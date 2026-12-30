"""Where the kept captures of an instance no longer state what a loaded import stated.

The identity journal names the captures of loaded imports only. After a withdrawal, an import that said
nothing new, and so was not loaded, can be the only one that still states a value.
"""

from bisect import bisect_right
from collections import defaultdict
from collections.abc import Collection, Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from itertools import groupby
from operator import attrgetter

from kn.identity.model import Seen, Version
from kn.identity.state import State

# The record that holds the KN fields in the metadata of an object. No listing returns them.
METADATA_PART = "/metadata"


@dataclass(frozen=True, slots=True)
class Listing:
    """The resources that one loaded import listed completely, and when its first page was read."""

    began: datetime
    resources: frozenset[str]


@dataclass(frozen=True, slots=True)
class Gap:
    """A time in which a record had one content, of which no named capture is kept."""

    # `<resource>:<pk>` with the part of the object that the record holds, if any.
    key: str
    version_id: str
    start: datetime
    last: datetime
    # When the record had other content or was gone, if an import showed that.
    end: datetime | None

    def spans(self, at: datetime) -> bool:
        return self.start < at and (self.end is None or at < self.end)


@dataclass(frozen=True, slots=True)
class _Seen:
    at: datetime
    position: int
    version_id: str
    digest: str
    capture: str


def object_key(key: str) -> str:
    """The listed object that a record belongs to."""
    return key.partition("/")[0]


def find_gaps(state: State, source_id: str, gone: Collection[str]) -> list[Gap]:
    """The gaps that the withdrawn captures left. At one time a record has at most one."""
    records: dict[str, list[_Seen]] = defaultdict(list)
    for event in state.events:
        item = event.payload
        if isinstance(item, Version):
            version_id, version = event.event_id, item
        elif isinstance(item, Seen):
            version_id, version = item.version_id, state.versions[item.version_id]
        else:
            continue
        if version.record.source == source_id:
            seen = _Seen(
                item.observed_at,
                event.sequence,
                version_id,
                version.content_digest,
                item.archive_record_id,
            )
            records[version.record.key].append(seen)
    found: list[Gap] = []
    for key, timeline in records.items():
        if any(item.capture in gone for item in timeline):
            timeline.sort(key=attrgetter("at", "position"))
            found.extend(_of_record(key, timeline, gone))
    return found


def _of_record(key: str, timeline: Sequence[_Seen], gone: Collection[str]) -> Iterator[Gap]:
    end: datetime | None = None
    for _, group in groupby(reversed(timeline), key=attrgetter("digest")):
        items = list(group)
        last, first = items[0], items[-1]
        if all(item.capture in gone for item in items):
            yield Gap(key, last.version_id, first.at, last.at, end)
        end = first.at


def end_at_listings(gaps: Iterable[Gap], listings: Iterable[Listing]) -> Iterator[Gap]:
    """End each gap at the first complete listing after it. That would have shown the record."""
    times: dict[str, list[datetime]] = defaultdict(list)
    for listing in sorted(listings, key=attrgetter("began")):
        for resource in listing.resources:
            times[resource].append(listing.began)
    for gap in gaps:
        shown = [] if gap.key.endswith(METADATA_PART) else times[gap.key.partition(":")[0]]
        after = bisect_right(shown, gap.last)
        ends = [at for at in (*shown[after : after + 1], gap.end) if at is not None]
        yield replace(gap, end=min(ends, default=None))
