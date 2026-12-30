"""Claims in force at an explicit valid time.

A query without a valid time keeps latest-recorded supersession. At a valid time a
`correction` successor, or an unknown kind, retires its predecessor at every instant. A
`scheduled` successor retires its predecessor only from the start of its correction chain; when
corrections branch, the earliest start among the branch heads applies, as in `claims_as_of`.
Validity is checked after that retirement, so a future-effective claim cannot win early and a
predecessor does not revive after its successor ends.

A claim that arrived late names the newer claim that it `precedes`. That claim then follows the late
one, and no longer the claim that both of them supersede.

A withdrawn claim keeps its place without its content, so what it replaced stays replaced.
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
    """Each claim with one that comes after it, by key, also when a late claim stands between."""
    for item in claims:
        if item.supersedes is not None:
            yield item.supersedes, item.key
        if item.precedes is not None:
            yield item.key, item.precedes


def followers(claims: Iterable[Placed]) -> Iterator[tuple[str, str]]:
    """Each claim with one that replaces it, by key; a late claim stands between two others."""
    held = list(claims)
    placed = {(item.supersedes, item.precedes) for item in held if item.precedes is not None}
    return (pair for pair in dict.fromkeys(replacements(held)) if pair not in placed)


def predecessors(claims: Iterable[Placed]) -> dict[str, str]:
    """The claim that each claim replaces, by key."""
    return {second: first for first, second in followers(claims)}


def retired(
    claims: Mapping[str, Placed],
    valid_time: datetime | None,
    extra: Collection[str] = (),
) -> set[str]:
    """Keys that recorded successors have retired at this valid time."""
    found = set(extra)
    successors: dict[str, list[Placed]] = defaultdict(list)
    for key, successor in followers(claims.values()):
        if successor in claims:
            successors[key].append(claims[successor])
    if valid_time is None:
        found.update(successors)
        return found
    instant = utc(valid_time)
    for predecessor, items in successors.items():
        if any(_retires(item, claims, instant) for item in items):
            found.add(predecessor)
    return found


def eligible(
    claims: Iterable[Claim], valid_time: datetime | None, retired_keys: Collection[str]
) -> list[Claim]:
    """Unretired claims, filtered by validity when a valid time is given."""
    current = [claim for claim in claims if claim.key not in retired_keys]
    if valid_time is None:
        return current
    return [claim for claim in current if covers(claim, valid_time)]


def _retires(successor: Placed, claims: Mapping[str, Placed], instant: datetime) -> bool:
    """A scheduled successor retires from the earliest start of its current revisions."""
    if kind(successor) != SCHEDULED:
        return True
    return any(start is None or instant >= start for start in _schedule_starts(successor, claims))


def _schedule_starts(claim: Placed, claims: Mapping[str, Placed]) -> list[datetime | None]:
    """The valid-from of every correction head of a scheduled successor, as `claims_as_of` reads.

    Each branch of corrections ends in a head that no correction supersedes; two corrections of
    one claim give two heads, and either can start the change.
    """
    corrections: dict[str, list[Placed]] = {}
    for first, second in followers(claims.values()):
        if (item := claims.get(second)) is not None and kind(item) != SCHEDULED:
            corrections.setdefault(first, []).append(item)
    starts: list[datetime | None] = []
    pending, seen = [claim], {claim.key}
    while pending:
        head = pending.pop()
        found = [item for item in corrections.get(head.key, ()) if item.key not in seen]
        if not found:
            starts.append(None if head.starts_at is None else utc(head.starts_at))
        seen.update(item.key for item in found)
        pending.extend(found)
    return starts
