"""When the source of a claim stated its value: its own observation and those of its repeats.

A confirmation adds an observed time and no claim. Where the newest value wins, a claim ranks by its
newest observation, so a value that its source still repeats stands before an older one of another
source. Where the first value holds, or the time only breaks a tie, the first observation counts, so
a repeat changes nothing. A repeat can arrive before or after the version that it repeats, and both
times read every repeat recorded by then, so the order of arrival does not matter.
"""

from bisect import bisect_right
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime
from itertools import accumulate
from typing import Self

from kn.evidence.model import Claim
from kn.evidence.policy import UpdatePolicy

_NEWEST_WINS = frozenset({"latest_observed", "priority"})


def newest_counts(policy: UpdatePolicy) -> bool:
    """Whether a claim of the field ranks by its newest observation instead of its first one."""
    return policy.time_basis == "observed" and policy.mode in _NEWEST_WINS


@dataclass(frozen=True, slots=True)
class Repeat:
    """One confirmation of a claim."""

    key: str
    claim_key: str
    observed_at: datetime
    recorded_at: datetime


@dataclass(frozen=True, slots=True)
class _Track:
    """The repeats of one claim in recording order, with the first and newest observation so far."""

    recorded: tuple[datetime, ...]
    first: tuple[datetime, ...]
    newest: tuple[datetime, ...]


@dataclass(frozen=True)
class Observations:
    """The repeats of claims, as recorded by `until` when it is given."""

    tracks: Mapping[str, _Track] = field(default_factory=dict)
    until: datetime | None = None

    @classmethod
    def of(cls, repeats: Iterable[Repeat]) -> Self:
        found: dict[str, list[Repeat]] = defaultdict(list)
        for item in repeats:
            found[item.claim_key].append(item)
        return cls({key: _track(items) for key, items in found.items()})

    def at(self, instant: datetime) -> Self:
        return replace(self, until=instant)

    def observed(self, claim: Claim, policy: UpdatePolicy) -> datetime:
        """The observation of the claim that counts under the policy."""
        span = self.span(claim.key)
        if span is None:
            return claim.observed_at
        first, newest = span
        if newest_counts(policy):
            return max(claim.observed_at, newest)
        return min(claim.observed_at, first)

    def span(self, claim_key: str) -> tuple[datetime, datetime] | None:
        """The first and the newest repeat of a claim, if it has any."""
        track = self.tracks.get(claim_key)
        if track is None:
            return None
        known = len(track.recorded)
        if self.until is not None:
            known = bisect_right(track.recorded, self.until)
        return (track.first[known - 1], track.newest[known - 1]) if known else None

    def times(self, claims: Iterable[Claim], policy: UpdatePolicy) -> dict[datetime, set[str]]:
        """When a repeat moved the observation that counts, with the claims that it moved."""
        moved: dict[datetime, set[str]] = defaultdict(set)
        newest = newest_counts(policy)
        for claim in claims:
            key = claim.key  # Deriving a key is slow, and a claim can have thousands of repeats.
            track = self.tracks.get(key)
            if track is None:
                continue
            known = replace(self, until=claim.recorded_at).observed(claim, policy)
            bounds = track.newest if newest else track.first
            for recorded, bound in zip(track.recorded, bounds, strict=True):
                if recorded > claim.recorded_at and (bound > known if newest else bound < known):
                    moved[recorded].add(key)
                    known = bound
        return dict(moved)


def _track(repeats: Iterable[Repeat]) -> _Track:
    ordered = sorted(repeats, key=lambda item: item.recorded_at)
    observed = [item.observed_at for item in ordered]
    return _Track(
        tuple(item.recorded_at for item in ordered),
        tuple(accumulate(observed, min)),
        tuple(accumulate(observed, max)),
    )
