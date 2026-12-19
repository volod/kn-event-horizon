"""Claims in force at an explicit valid time.

A query without a valid time keeps latest-recorded supersession. At a valid time a
`correction` successor, or an unknown kind, retires its predecessor at every instant. A
`scheduled` successor retires its predecessor only from the start of its correction chain.
Validity is checked after that retirement, so a future-effective claim cannot win early and a
predecessor does not revive after its successor ends.
"""

from collections.abc import Collection, Iterable, Mapping
from datetime import datetime

from kn.evidence.model import Claim
from kn.review.model import utc

SCHEDULED = "scheduled"
CORRECTION = "correction"


def kind(claim: Claim) -> str:
    """Unknown revision kind means a correction."""
    return claim.revision_kind or CORRECTION


def covers(claim: Claim, valid_time: datetime) -> bool:
    """Half-open validity; a null bound is unknown or open and never excludes the claim."""
    instant = utc(valid_time)
    start, end = claim.valid_from, claim.valid_to
    if start is not None and start.at > instant:
        return False
    return end is None or end.at > instant


def retired(
    claims: Mapping[str, Claim],
    valid_time: datetime | None,
    extra: Collection[str] = (),
) -> set[str]:
    """Keys that recorded successors have retired at this valid time."""
    found = set(extra)
    successors: dict[str, list[Claim]] = {}
    for claim in claims.values():
        if claim.supersedes:
            successors.setdefault(claim.supersedes, []).append(claim)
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


def _retires(successor: Claim, claims: Mapping[str, Claim], instant: datetime) -> bool:
    if kind(successor) != SCHEDULED:
        return True
    start = _schedule_start(successor, claims)
    return start is None or instant >= start


def _schedule_start(claim: Claim, claims: Mapping[str, Claim]) -> datetime | None:
    """The valid-from of the correction head of a scheduled successor."""
    head = claim
    seen = {claim.key}
    while True:
        nxt = _correction_successor(head, claims)
        if nxt is None or nxt.key in seen:
            break
        head = nxt
        seen.add(head.key)
    return None if head.valid_from is None else utc(head.valid_from.at)


def _correction_successor(claim: Claim, claims: Mapping[str, Claim]) -> Claim | None:
    found = [
        item for item in claims.values() if item.supersedes == claim.key and kind(item) != SCHEDULED
    ]
    if not found:
        return None
    return min(found, key=lambda item: (item.recorded_at, item.key))
