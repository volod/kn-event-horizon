"""Claims in force at an explicit valid time.

A query without a valid time keeps latest-recorded supersession. At a valid time a
`correction` successor, or an unknown kind, retires its predecessor at every instant. A
`scheduled` successor retires its predecessor only from the start of its correction chain; when
corrections branch, the earliest start among the branch heads applies, as in `claims_as_of`.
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
    """A scheduled successor retires from the earliest start of its current revisions."""
    if kind(successor) != SCHEDULED:
        return True
    return any(start is None or instant >= start for start in _schedule_starts(successor, claims))


def _schedule_starts(claim: Claim, claims: Mapping[str, Claim]) -> list[datetime | None]:
    """The valid-from of every correction head of a scheduled successor, as `claims_as_of` reads.

    Each branch of corrections ends in a head that no correction supersedes; two corrections of
    one claim give two heads, and either can start the change.
    """
    corrections: dict[str, list[Claim]] = {}
    for item in claims.values():
        if item.supersedes is not None and kind(item) != SCHEDULED:
            corrections.setdefault(item.supersedes, []).append(item)
    starts: list[datetime | None] = []
    pending, seen = [claim], {claim.key}
    while pending:
        head = pending.pop()
        found = [item for item in corrections.get(head.key, ()) if item.key not in seen]
        if not found:
            starts.append(None if head.valid_from is None else utc(head.valid_from.at))
        seen.update(item.key for item in found)
        pending.extend(found)
    return starts
