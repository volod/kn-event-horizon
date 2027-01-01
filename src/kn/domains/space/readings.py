"""The readings that one source record states in one observation table.

A reading is what the record states now. A changed value corrects it, because an unknown revision
kind is a correction. A `scheduled` change starts another reading and keeps the one before it, as the
selection at a valid time does. A later correction reaches every reading that had the old value. A
source that reports a time series gives each reading its own record.
"""

from collections.abc import Iterable, Mapping

from kn.evidence.model import Claim
from kn.evidence.supersession import SCHEDULED, followers, kind
from kn.evidence.withdrawn import WithdrawnClaim

type Held = Claim | WithdrawnClaim


def readings(claims: Iterable[Claim], withdrawn: Iterable[WithdrawnClaim]) -> list[list[Claim]]:
    """The current claims of each reading, oldest first.

    A reading with a withdrawn part is left out, because the rest of it says something else.
    """
    # A claim that renews a withdrawn one holds its place, so it comes last.
    items: list[Held] = [*withdrawn, *claims]
    held = {item.place: item for item in items}
    pairs = [
        (first, second) for first, second in followers(items) if {first, second} <= held.keys()
    ]
    levels = _levels(held, {second: first for first, second in pairs})
    ends = _ends(pairs, levels)
    found = (
        [item for place, item in held.items() if levels[place] <= level < ends[place]]
        for level in sorted({0, *levels.values()})
    )
    return [
        [item for item in reading if isinstance(item, Claim)]
        for reading in found
        if reading and not any(isinstance(item, WithdrawnClaim) for item in reading)
    ]


def _ends(pairs: Iterable[tuple[str, str]], levels: Mapping[str, int]) -> dict[str, int]:
    """The first reading that no longer has each claim: that of the earliest one that replaces it."""
    ends = dict.fromkeys(levels, len(levels))
    for first, second in pairs:
        ends[first] = min(ends[first], levels[second])
    return ends


def _levels(held: Mapping[str, Held], before: Mapping[str, str]) -> dict[str, int]:
    """How many scheduled changes of the record had happened when each claim was stated."""
    changes = {key: held[key].source_version_id for key in before if kind(held[key]) == SCHEDULED}
    latest = _latest_changes(held, before, changes)
    earlier: dict[str, set[str]] = {version: set() for version in changes.values()}
    for key, version in changes.items():
        found = latest[before[key]]
        if found is not None and found != version:
            earlier[version].add(found)
    recorded = {version: held[key].recorded_at for key, version in changes.items()}
    given = sorted(earlier, key=lambda version: (recorded[version], version))
    rank = {version: place for place, version in enumerate(_in_order(given, earlier), 1)}
    return {key: 0 if found is None else rank[found] for key, found in latest.items()}


def _latest_changes(
    held: Iterable[str], before: Mapping[str, str], changes: Mapping[str, str]
) -> dict[str, str | None]:
    """The source version of the scheduled change at or before each place."""
    latest: dict[str, str | None] = {}
    for start in held:
        path: list[str] = []
        place: str | None = start
        while place is not None and place not in latest:
            path.append(place)
            place = before.get(place)
        found = None if place is None else latest[place]
        for key in reversed(path):
            found = changes.get(key, found)
            latest[key] = found
    return latest


def _in_order(given: list[str], earlier: Mapping[str, set[str]]) -> list[str]:
    """The changes as they were recorded, except that a late one goes before those that follow it."""
    left, ordered = list(given), dict[str, None]()
    while left:
        ready = next((item for item in left if earlier[item] <= ordered.keys()), left[0])
        left.remove(ready)
        ordered[ready] = None
    return list(ordered)
