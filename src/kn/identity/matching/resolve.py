"""Pure, deterministic resolution over an identity registry snapshot."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from kn.contracts.model import canonical
from kn.identity.disjoint import excluded
from kn.identity.matching.comparators import AGREEING_OUTCOMES, DISAGREE
from kn.identity.matching.drift import guard
from kn.identity.matching.former import all_retired, record_owners, takers
from kn.identity.matching.observe import Observation
from kn.identity.matching.registry import (
    anchor,
    authoritative_targets,
    blocked_owners,
    current_attributes,
    is_comparable,
    surviving,
)
from kn.identity.matching.scoring import Value, blocks, prepare, score, shortcut
from kn.identity.model import (
    Candidate,
    Match,
    MatchDecision,
    MatchRoute,
    MatchTrace,
    without_kn_ids,
)
from kn.identity.profiles import Profile
from kn.identity.state import State


@dataclass(frozen=True)
class Decision:
    route: MatchRoute
    decision: MatchDecision
    candidates: tuple[Candidate, ...] = ()
    selected: str | None = None


def _rank(candidates: list[Candidate]) -> tuple[Candidate, ...]:
    return tuple(sorted(candidates, key=lambda item: (-item.score, item.kn_id)))


def _exact(state: State, incoming: Observation, entity_class: str) -> Decision | None:
    """The object of an identifier or a link. The record can state a class that it lacks."""
    authority, occupied = authoritative_targets(state, incoming.authoritative, incoming.observed_at)
    hits = {
        kn_id: shortcut(kn_id, "authoritative_key", tuple(canonical(key.parts) for key in keys))
        for kn_id, keys in authority.items()
    }
    owners = record_owners(state, incoming.record)
    if not hits and all_retired(state, owners):
        return Decision("retired", "left_out")
    held = takers(state, incoming.record)
    source_key = (canonical(incoming.record.model_dump(mode="json")),)
    for owner in held:
        hits.setdefault(owner, shortcut(owner, "existing_link", source_key))
    linked = state.link_owner(incoming.record) is not None
    if occupied or len(hits) > 1 or (linked and not held):
        return Decision("conflict", "review", _rank(list(hits.values())))
    if hits:
        ((kn_id, candidate),) = hits.items()
        route: MatchRoute = "authoritative_key" if kn_id in authority else "existing_link"
        return _only(state, candidate, route, entity_class)
    if owners or anchor(state, incoming.record) is not None:
        # The record has an object that cannot take it, or it anchored one and a person unlinked it.
        return Decision("conflict", "review")
    return None


def _only(state: State, candidate: Candidate, route: MatchRoute, entity_class: str) -> Decision:
    """The one object of a record takes it, unless the classes of the two are disjoint."""
    if excluded(state, candidate.kn_id, entity_class):
        return Decision("conflict", "review", (candidate,))
    return Decision(route, "link", (candidate,), candidate.kn_id)


def can_link(profile: Profile, ranked: tuple[Candidate, ...]) -> bool:
    """True when a calibrated profile may auto-link the leading candidate."""
    best = ranked[0]
    if not profile.calibrated or best.probability < profile.link_threshold:
        return False
    if len(ranked) > 1:
        runner_up = ranked[1]
        if best.probability <= runner_up.probability:
            return False
        if best.probability - runner_up.probability < profile.minimum_margin:
            return False
    outcomes = _discriminating_outcomes(profile, best)
    # Objects that differ in a discriminating attribute never link automatically.
    return DISAGREE not in outcomes and bool(outcomes & AGREEING_OUTCOMES)


def _discriminating_outcomes(profile: Profile, candidate: Candidate) -> set[str]:
    discriminators = {item.field_id for item in profile.attributes if item.discriminating}
    return {item.outcome for item in candidate.features if item.field_id in discriminators}


def _best(
    profile: Profile,
    kn_id: str,
    left: Mapping[str, Value],
    views: Iterable[Mapping[str, Value]],
) -> Candidate | None:
    """Score each contributing record's view and keep the highest-scoring one.

    Of equal scores, a view that disagrees on a discriminating attribute represents the object, so
    the tie goes to review. Then the compared values decide, without the values of KN IDs, and then
    the record that was journaled first. The order of record keys takes no part.
    """
    scored = [score(profile, kn_id, left, view) for view in views]
    top = max((item.score for item in scored), default=None)
    tied = [item for item in scored if item.score == top]
    return min(tied, key=lambda item: _tie_break(profile, item), default=None)


def _tie_break(profile: Profile, candidate: Candidate) -> tuple[bool, str]:
    disagrees = DISAGREE in _discriminating_outcomes(profile, candidate)
    compared = [item.model_dump(mode="json") for item in candidate.features]
    return not disagrees, without_kn_ids(canonical(compared))


def _blocked(
    profile: Profile,
    left: Mapping[str, Value],
    right: Mapping[str, tuple[dict[str, Value], ...]],
) -> tuple[Candidate, ...]:
    """Rank candidates by their best view among the views that share a blocking key."""
    candidates = (
        _best(profile, kn_id, left, [view for view in views if blocks(profile, left, view)])
        for kn_id, views in right.items()
    )
    return _rank([item for item in candidates if item is not None])


def _aliases(state: State, incoming: Observation, entity_class: str) -> set[str]:
    """Follow redirects, so an alias that names a merged or split object reaches its successors."""
    known = (key for key in incoming.aliases if key in state.objects)
    return {
        successor
        for key in known
        for successor in state.resolve(key)
        if is_comparable(state, entity_class, successor)
    }


def _names_retired(state: State, incoming: Observation) -> bool:
    """Whether an alias names an object that is retired, so the record is not of a new one."""
    known = (key for key in incoming.aliases if key in state.objects)
    return any(
        state.objects[successor].state == "retired"
        for key in known
        for successor in state.resolve(key)
    )


def _scored(state: State, profile: Profile, incoming: Observation) -> Decision:
    left = prepare(
        profile, {item.field_id: surviving(state, item.value) for item in incoming.attributes}
    )
    aliases = _aliases(state, incoming, profile.entity_class)
    possible = blocked_owners(state, profile, left) | aliases
    right = {
        kn_id: tuple(prepare(profile, raw) for raw in views)
        for kn_id, views in current_attributes(state, possible, incoming.observed_at).items()
    }
    blocked = _blocked(profile, left, right)
    if blocked and can_link(profile, blocked):
        return Decision("scored_match", "link", blocked, blocked[0].kn_id)
    if aliases:
        known = {item.kn_id for item in blocked}
        return Decision(
            "alias", "review", _with_aliases(profile, left, right, blocked, aliases - known)
        )
    if blocked and blocked[0].probability >= profile.review_threshold:
        return Decision("scored_match", "review", blocked)
    if _names_retired(state, incoming):
        return Decision("retired", "left_out")
    return Decision("no_match", "mint", blocked)


def _with_aliases(
    profile: Profile,
    left: Mapping[str, Value],
    right: Mapping[str, tuple[dict[str, Value], ...]],
    blocked: tuple[Candidate, ...],
    aliases: set[str],
) -> tuple[Candidate, ...]:
    scored = [_best(profile, key, left, right.get(key) or ({},)) for key in aliases]
    return _rank([*blocked, *(item for item in scored if item is not None)])


def resolve(state: State, profile: Profile, incoming: Observation) -> Match:
    """Resolve at the observation instant. Candidate selection never changes registry state."""
    result = _exact(state, incoming, profile.entity_class) or _scored(state, profile, incoming)
    profile_digest = profile.digest
    match = Match(
        record=incoming.record,
        profile_digest=profile_digest,
        profile_version=profile.version,
        decision=result.decision,
        selected=result.selected,
        candidates=result.candidates,
        trace=MatchTrace(
            route=result.route,
            request_digest=incoming.fingerprint(profile_digest),
            source_version=incoming.version,
            prior=profile.prior,
        ),
    )

    return guard(state, profile, incoming, match)
