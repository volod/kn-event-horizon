"""Claims in force at an explicit valid time.

A query without a valid time keeps latest-recorded supersession. At a valid time a
`correction` successor, or an unknown kind, retires its predecessor at every instant. A
`scheduled` successor retires its predecessor only from the start of its correction chain; when
corrections branch, the earliest start among the branch heads applies, as in `claims_as_of`.
Validity is checked after that retirement, so a future-effective claim cannot win early and a
predecessor does not revive after its successor ends.

A claim that arrived late names the newer claim that it `precedes`. That claim then follows the late
one, and no longer the claim that both of them supersede.

A withdrawn claim keeps its place without its content, so what it replaced stays replaced. A claim
that `renews` it, because the source stated the same again, stands in that place. The order is one of
places, and every claim names the first holder of a place.
"""

from collections import defaultdict
from collections.abc import Collection, Iterable, Iterator, Mapping
from datetime import datetime
from typing import Protocol

from kn.evidence.model import Claim
from kn.instants import utc

SCHEDULED = "scheduled"
CORRECTION = "correction"


class Placed(Protocol):
    """The place of a claim among the others: a claim, or a withdrawn one without content."""

    @property
    def key(self) -> str: ...
    @property
    def place(self) -> str: ...
    @property
    def supersedes(self) -> str | None: ...
    @property
    def precedes(self) -> str | None: ...
    @property
    def revision_kind(self) -> str | None: ...
    @property
    def starts_at(self) -> datetime | None: ...
    @property
    def recorded_at(self) -> datetime: ...


def kind(claim: Placed) -> str:
    """Unknown revision kind means a correction."""
    return claim.revision_kind or CORRECTION


def covers(claim: Claim, valid_time: datetime) -> bool:
    """Half-open validity; a null bound is unknown or open and never excludes the claim."""
    instant = utc(valid_time)
    start, end = claim.valid_from, claim.valid_to
    if start is not None and start.at > instant:
        return False
    return end is None or end.at > instant


def replacements(claims: Iterable[Placed]) -> Iterator[tuple[str, str]]:
    """Each claim with one that comes after it, by place, also when a late claim stands between."""
    for item in claims:
        if item.supersedes is not None:
            yield item.supersedes, item.place
        if item.precedes is not None:
            yield item.place, item.precedes


def followers(claims: Iterable[Placed]) -> Iterator[tuple[str, str]]:
    """Each claim with one that replaces it, by place; a late claim stands between two others."""
    held = list(claims)
    placed = {(item.supersedes, item.precedes) for item in held if item.precedes is not None}
    return (pair for pair in dict.fromkeys(replacements(held)) if pair not in placed)


def predecessors(claims: Iterable[Placed]) -> dict[str, str]:
    """The claim that each claim replaces, by place."""
    return {second: first for first, second in followers(claims)}


def retired(
    claims: Mapping[str, Placed],
    valid_time: datetime | None,
    extra: Collection[str] = (),
) -> set[str]:
    """Keys that recorded successors have retired at this valid time."""
    places = {item.place: item for item in claims.values()}
    successors: dict[str, list[Placed]] = defaultdict(list)
    for place, successor in followers(claims.values()):
        if successor in places:
            successors[place].append(places[successor])
    ended = set(successors)
    if valid_time is not None:
        instant = utc(valid_time)
        ended = {
            place
            for place, items in successors.items()
            if any(_retires(item, places, instant) for item in items)
        }
    return {*extra, *(key for key, item in claims.items() if item.place in ended)}


def replaced_from(claims: Collection[Placed]) -> dict[str, datetime | None]:
    """The time from which each replaced claim no longer holds, by key; none means at any time.

    Only a scheduled successor leaves its predecessor in force, until the change starts.
    """
    places = {item.place: item for item in claims}
    ended: dict[str, datetime | None] = {}
    for place, follower in followers(claims):
        successor = places.get(follower)
        if successor is None:
            continue
        starts = [None] if kind(successor) != SCHEDULED else _schedule_starts(successor, places)
        known = [ended[place]] if place in ended else []
        found = [item for item in (*starts, *known) if item is not None]
        ended[place] = None if None in (*starts, *known) else min(found)
    return {item.key: ended[item.place] for item in claims if item.place in ended}


def eligible(
    claims: Iterable[Claim], valid_time: datetime | None, retired_keys: Collection[str]
) -> list[Claim]:
    """Unretired claims, filtered by validity when a valid time is given."""
    current = [claim for claim in claims if claim.key not in retired_keys]
    if valid_time is None:
        return current
    return [claim for claim in current if covers(claim, valid_time)]


def _retires(successor: Placed, places: Mapping[str, Placed], instant: datetime) -> bool:
    """A scheduled successor retires from the earliest start of its current revisions."""
    if kind(successor) != SCHEDULED:
        return True
    return any(start is None or instant >= start for start in _schedule_starts(successor, places))


def _schedule_starts(claim: Placed, places: Mapping[str, Placed]) -> list[datetime | None]:
    """The valid-from of every correction head of a scheduled successor, as `claims_as_of` reads.

    Each branch of corrections ends in a head that no correction supersedes; two corrections of
    one claim give two heads, and either can start the change.
    """
    corrections: dict[str, list[Placed]] = {}
    for first, second in followers(places.values()):
        if (item := places.get(second)) is not None and kind(item) != SCHEDULED:
            corrections.setdefault(first, []).append(item)
    starts: list[datetime | None] = []
    pending, seen = [claim], {claim.place}
    while pending:
        head = pending.pop()
        found = [item for item in corrections.get(head.place, ()) if item.place not in seen]
        if not found:
            starts.append(None if head.starts_at is None else utc(head.starts_at))
        seen.update(item.place for item in found)
        pending.extend(found)
    return starts
