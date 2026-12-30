"""Canonical fact projection: subjects under survivors, and knowledge-time versions.

Claims about a merged object are selected under its survivor. Claims about a split object can
follow a source link to one successor.
An emptied claim states no value under any condition set, so it joins its predecessor's subject.
A claim superseded by a claim of another subject, such as a correction of its conditions, leaves
selection when its successor is recorded (`successors`).
`history` replays selection at every recorded claim time and every time a decision about its
claims changes, so its versions depend only on stored data. `kn.evidence.fact_store` stores them.
"""

from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from itertools import chain
from typing import Self

from kn.evidence.facts import CanonicalFact, SelectionOutcome
from kn.evidence.model import Claim
from kn.evidence.observations import Observations, newest_counts
from kn.evidence.origins import origin_times
from kn.evidence.policy import UpdatePolicy
from kn.evidence.ranking import Context, Resolve, Reviews, ReviewSnapshot
from kn.evidence.records import Record
from kn.evidence.selection import Selection, Subject, select
from kn.evidence.supersession import Placed, predecessors, replacements
from kn.evidence.withdrawn import WithdrawnClaim

type SplitOwner = Callable[[str, str, tuple[str, ...]], str | None]


def subjects(
    claims: Iterable[Claim],
    resolve: Resolve,
    *,
    split_owner: SplitOwner | None = None,
    withdrawn: Iterable[WithdrawnClaim] = (),
) -> tuple[dict[Subject, list[Claim]], list[Claim]]:
    """Claims by terminal subject, and any claims that cannot be placed."""
    known, gone = list(claims), {item.key: item for item in withdrawn}
    by_place = {claim.place: claim for claim in known}
    before = predecessors([*known, *gone.values()])
    grouped: dict[Subject, list[Claim]] = {}
    unattributed: list[Claim] = []
    for claim in known:
        home = _home(claim, by_place, before)
        previous = before.get(home.place, "")
        if previous not in by_place and lost_conditions(home, gone.get(previous)):
            unattributed.append(claim)
            continue
        targets = resolve(home.kn_id)
        owner = targets[0] if len(targets) == 1 else None
        if owner is None and split_owner is not None:
            owner = split_owner(home.record_id, home.source_version_id, targets)
        if owner is None:
            unattributed.append(claim)
            continue
        grouped.setdefault(Subject.of(home, owner), []).append(claim)
    return grouped, unattributed


def _home(claim: Claim, by_place: Mapping[str, Claim], before: Mapping[str, str]) -> Claim:
    """The claim whose subject this claim belongs to: an emptied claim follows its predecessor."""
    seen = {claim.place}
    while claim.change_kind == "emptied":
        predecessor = by_place.get(before.get(claim.place, ""))
        if predecessor is None or predecessor.place in seen:
            break
        claim = predecessor
        seen.add(claim.place)
    return claim


def lost_conditions(claim: Claim, before: WithdrawnClaim | None) -> bool:
    """Whether nothing tells which value an empty statement empties.

    It names no conditions, and those of the value went with the withdrawn claim before it.
    """
    unnamed = claim.change_kind == "emptied" and not claim.conditions
    return unnamed and before is not None and before.conditional


def successors(claims: Iterable[Placed]) -> dict[str, datetime]:
    """When each superseded claim's first successor was recorded, whatever its subject.

    A late claim between two others does not change when the older one was replaced.
    """
    known = list(claims)
    recorded: dict[str, datetime] = {}
    for claim in known:
        at = claim.recorded_at
        recorded[claim.place] = min(at, recorded.get(claim.place, at))
    first: dict[str, datetime] = {}
    for place, successor in replacements(known):
        if (time := recorded.get(successor)) is not None:
            first[place] = min(time, first.get(place, time))
    return {claim.key: first[claim.place] for claim in known if claim.place in first}


@dataclass(frozen=True)
class Version:
    """One fact version, its knowledge end, and claims evaluated while it stayed current."""

    selection: Selection
    fact: CanonicalFact
    arrivals: tuple[SelectionOutcome, ...] = ()

    @property
    def records(self) -> tuple[Record, ...]:
        opened = self.selection.items
        return (*opened, self.fact, *self.selection.outcomes(self.fact), *self.arrivals)

    def closed(self, instant: datetime) -> Self:
        return replace(self, fact=self.fact.model_copy(update={"knowledge_to": instant}))


def history(
    subject: Subject,
    claims: Iterable[Claim],
    policy: UpdatePolicy,
    context: Context,
    superseded: Mapping[str, datetime] | None = None,
    *,
    withdrawn: Collection[WithdrawnClaim] = (),
) -> list[Version]:
    """Fact versions in knowledge order; a version ends when the next starts or nothing applies.

    Selection is replayed at every claim recording time, every time a decision or origin-group
    assignment about these claims changes, every time a repeat moves the observation by which one of
    them ranks and every time a claim of another subject supersedes one of them (`successors`). A
    claim that changes nothing a version states (an ignored claim, a new runner-up) adds its outcome
    to that version. A repeat of the selected value adds nothing. A `withdrawn` claim is in no version,
    and the claim that it replaced ends when it was recorded.
    """
    known = list(claims)
    keys = {claim.key for claim in known}
    retiring = {key: at for key, at in (superseded or {}).items() if key in keys}
    recorded = {claim.recorded_at for claim in known} | set(retiring.values())
    changed = (
        recorded | _review_times(context.reviews, known) | origin_times(context.origins, known)
    )
    repeated = context.observations.times(known, policy)
    versions: list[Version] = []
    current: Selection | None = None
    for instant in sorted(changed | repeated.keys()):
        if instant not in changed and _stays(current, repeated[instant], policy):
            continue
        visible, gone = _recorded(known, instant), _recorded(withdrawn, instant)
        at = context.at(instant)
        retired = frozenset(key for key, time in retiring.items() if time <= instant)
        result = select(subject, visible, policy, at, instant, current, retired, withdrawn=gone)
        arrived = {claim.key for claim in visible if claim.recorded_at == instant}
        current = _record(versions, current, result, instant, arrived)
    return versions


def _recorded[T: Placed](items: Iterable[T], instant: datetime) -> list[T]:
    return [item for item in items if item.recorded_at <= instant]


def _stays(current: Selection | None, repeated: Collection[str], policy: UpdatePolicy) -> bool:
    """Whether only the selected claim got a newer observation, so it still wins."""
    if current is None or current.items or current.fact.claim_key is None:
        return False
    return newest_counts(policy) and set(repeated) == {current.fact.claim_key}


def _record(
    versions: list[Version],
    current: Selection | None,
    result: Selection | None,
    instant: datetime,
    arrived: Collection[str],
) -> Selection | None:
    """Add the selection at the instant to the open version, or start a new one; the current."""
    if current is not None and result is not None and result.state == current.state:
        last = versions[-1]
        rows = result.outcomes(last.fact, arrived)
        versions[-1] = replace(last, arrivals=(*last.arrivals, *rows))
        return current
    if current is not None:
        versions[-1] = versions[-1].closed(instant)
    if result is not None:
        versions.append(Version(result, result.fact))
    return result


type _View = tuple[tuple[datetime | None, ...], ...]


def _view(state: Reviews | ReviewSnapshot, keys: list[str], refs: list[str]) -> _View:
    """The decision times that selection of these claims reads from one review state."""
    return (
        tuple(state.selected.get(key) for key in keys),
        tuple(state.rejected.get(key) for key in keys),
        tuple(state.decisions.get(ref) for ref in refs),
    )


def _review_times(reviews: Reviews, claims: Collection[Claim]) -> set[datetime]:
    """When the decisions about these claims change; other decisions cannot change their fact."""
    keys = sorted({claim.key for claim in claims})
    refs = sorted({claim.decision_ref for claim in claims if claim.decision_ref is not None})
    if not reviews.snapshots:
        stated = chain.from_iterable(_view(reviews, keys, refs))
        return {time for time in stated if time is not None}
    changed: set[datetime] = set()
    last = _view(Reviews(), keys, refs)
    for state in reviews.snapshots:
        seen = _view(state, keys, refs)
        if seen != last:
            changed.add(state.at)
            last = seen
    return changed


def stale(
    fact: CanonicalFact,
    policy: UpdatePolicy,
    at: datetime,
    observations: Observations | None = None,
) -> timedelta | None:
    """The winner's age when a `latest_observed` value is older than its freshness threshold.

    A threshold of zero declares no freshness limit. A stale value is never shown as current. The
    criteria of a fact version hold the time at which it opened, so pass the repeats of its claim.
    """
    observed = fact.winner_criteria.data_time
    limit = timedelta(seconds=policy.freshness_seconds)
    if policy.mode != "latest_observed" or fact.claim_key is None or observed is None:
        return None
    repeats = None if observations is None else observations.span(fact.claim_key)
    if repeats is not None and newest_counts(policy):
        observed = max(observed, repeats[1])
    age = at - observed
    return age if policy.freshness_seconds and age > limit else None
