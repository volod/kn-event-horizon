"""Validated identity effects of an accepted queue choice, recoverable after interruption."""

from kn.identity.events import QUEUE_REF, Event, event
from kn.identity.journal import LockedJournal, new_id
from kn.identity.matching.ingest import observations
from kn.identity.matching.observe import Observation
from kn.identity.matching.registry import holder
from kn.identity.model import Attribute, Identifier, Link, Mint, Payload, Unlink
from kn.identity.profiles import Profile
from kn.identity.state import State, record_key, replay
from kn.interchange.package_records import PACKAGE_SOURCE_ID
from kn.review.model import Choice, Decision
from kn.review.targets import TargetUnavailable

ACCEPTED = frozenset({"accept", "supersede"})
# Only a scored match can be a mistake about two objects. A conflict is about a known one.
SEPARABLE = "identity_match"
CORRECT = (
    "this decision already gave the record its object; correct it with the kn identity commands"
)


def effects(locked: LockedJournal, decision: Decision) -> tuple[Event, ...]:
    """The identity events that a decision still has to add.

    An accepted match links the record to the chosen object. A rejected match of a package gives its
    record an object of its own, because a package imports only as a whole. Any other rejection, such
    as one of a record that an import can leave out, changes no identity.
    """
    choice = decision.queue
    if choice is None or not choice.kind.startswith("identity_"):
        return ()
    match_id = str(decision.target.key[0].value)
    if decision.outcome not in ACCEPTED and not _separates(locked.state, decision, match_id):
        return ()
    if decision.outcome in ACCEPTED and choice.selected is None:
        raise ValueError("accepting an identity item requires a candidate")
    incoming, profile = _context(locked.state, match_id)
    ref = QUEUE_REF + decision.decision_id
    prior = next((entry for entry in locked.state.events if entry.decision_ref == ref), None)
    state = replay(locked.state.events[: prior.sequence - 1]) if prior else locked.state
    if state.record_matches[record_key(incoming.record)] != match_id:
        raise TargetUnavailable("stale", "stale identity choice; review the latest observation")
    if decision.outcome in ACCEPTED:
        payloads = _payloads(state, profile, incoming, str(choice.selected))
    else:
        payloads = _separation(state, profile, incoming, prior)
    planned = _events(state, payloads, decision)
    if prior:
        prefix = tuple(locked.state.events[prior.sequence - 1 : prior.sequence - 1 + len(planned)])
        if prefix != planned[: len(prefix)]:
            raise ValueError("identity history diverged from review effects")
        return planned[len(prefix) :]
    return planned


def _separates(state: State, decision: Decision, match_id: str) -> bool:
    match = state.matches.get(match_id)
    return (
        decision.outcome == "reject"
        and decision.queue is not None
        and decision.queue.kind == SEPARABLE
        and match is not None
        and match.record.source == PACKAGE_SOURCE_ID
    )


def _separate_object(state: State, incoming: Observation) -> str | None:
    """The object that an earlier rejection gave this record, while the record still has it."""
    link = state.record_link(incoming.record)
    if link is None or not (link.event.decision_ref or "").startswith(QUEUE_REF):
        return None
    return link.kn_id if state.anchors.get(record_key(incoming.record)) == link.kn_id else None


def _separation(
    state: State, profile: Profile, incoming: Observation, prior: Event | None
) -> list[Payload]:
    if _separate_object(state, incoming) is not None:
        return []
    if state.record_link(incoming.record) is not None:
        raise ValueError(CORRECT)
    _require_authority(state, incoming, None)
    # A repeated decision keeps the KN ID that its first event made public.
    made = prior.payload if prior else None
    minted = made.kn_id if isinstance(made, Mint) else new_id(incoming.observed_at)
    return [
        Mint(kn_id=minted, entity_class=profile.entity_class, anchor=incoming.record),
        Link(record=incoming.record, kn_id=minted, method="review_decision"),
        *observations(state, profile, incoming, minted, before=None),
    ]


def _context(state: State, match_id: str) -> tuple[Observation, Profile]:
    match = state.matches.get(match_id)
    if match is None:
        raise TargetUnavailable("missing", "identity match disappeared")
    if match.review_observation is None or match.review_profile is None:
        raise ValueError("only a review match can be accepted")
    incoming = Observation.model_validate_json(match.review_observation)
    profile = Profile.model_validate_json(match.review_profile)
    if profile.digest != match.profile_digest or incoming.record != match.record:
        raise ValueError("identity observation does not match its recorded profile")
    return incoming, profile


def _payloads(
    state: State, profile: Profile, incoming: Observation, selected: str
) -> list[Payload]:
    state.active(selected)
    if _separate_object(state, incoming) not in {None, selected}:
        raise ValueError(CORRECT)
    _require_authority(state, incoming, selected)
    payloads: list[Payload] = []
    linked = False
    for holding in state.links(incoming.record):
        if holding.ended_event is None:
            if holding.kn_id == selected:
                linked = True
            else:
                payloads.append(Unlink(record=incoming.record, kn_id=holding.kn_id))
    if not linked:
        payloads.append(Link(record=incoming.record, kn_id=selected, method="review_decision"))
    payloads.extend(observations(state, profile, incoming, selected, before=None))
    return payloads


def _require_authority(state: State, incoming: Observation, selected: str | None) -> None:
    for key in incoming.authoritative:
        current, reserved = holder(state, key, incoming.observed_at)
        if reserved:
            raise ValueError("authoritative key has a reserved validity interval")
        if current is not None:
            owner, identifier = current
            if owner != selected or identifier.authority != "authoritative":
                raise ValueError(
                    "authoritative key conflicts with the selected identity; resolve ownership first"
                )


def _events(state: State, payloads: list[Payload], decision: Decision) -> tuple[Event, ...]:
    previous = state.events[-1] if state.events else None
    planned = []
    for payload in payloads:
        previous = event(
            payload,
            previous=previous,
            occurred_at=decision.performed_at,
            actor=decision.reviewer,
            reason=decision.reason,
            evidence=decision.evidence,
            decision_ref=QUEUE_REF + decision.decision_id,
        )
        planned.append(previous)
    # Validate the whole batch before the decision becomes durable.
    probe = replay(state.events)
    for value in planned:
        probe.apply(value)
    return tuple(planned)


def validate_reference(value: Event, decision: Decision) -> None:
    choice = decision.queue
    if (
        choice is None
        or not choice.kind.startswith("identity_")
        or not _is_effect(value.payload, decision.outcome, choice)
        or value.actor != decision.reviewer
        or value.reason != decision.reason
        or value.evidence != decision.evidence
        or value.occurred_at != decision.performed_at
    ):
        raise ValueError("identity effect differs from its durable queue decision")


def _is_effect(payload: Payload, outcome: str, choice: Choice) -> bool:
    """An accepted choice names the selected object, and a rejection never names a candidate."""
    if outcome in ACCEPTED:
        return isinstance(payload, Unlink) or (
            isinstance(payload, Link | Identifier | Attribute) and payload.kn_id == choice.selected
        )
    return (
        outcome == "reject"
        and choice.kind == SEPARABLE
        and isinstance(payload, Mint | Link | Identifier | Attribute)
        and payload.kn_id not in choice.candidates
    )
