"""Lifecycle validation and ownership changes for durable replay."""

from datetime import datetime

from kn.identity.events import Event
from kn.identity.issuers import same_issuer
from kn.identity.model import Identifier, Link, Merge, Reclassify, Restore, Retire, Split, Unlink
from kn.identity.state import Holding, State


def transition(state: State, event: Event) -> None:
    payload = event.payload
    if isinstance(payload, Unlink):
        _unlink(state, payload, event)
    elif isinstance(payload, Restore):
        _restore(state, payload, event)
    elif isinstance(payload, Retire):
        _retire(state, payload, event)
    elif isinstance(payload, Merge):
        _merge(state, payload, event)
    elif isinstance(payload, Split):
        _split(state, payload, event)
    elif isinstance(payload, Reclassify):
        _reclassify(state, payload, event)
    else:
        raise ValueError("unsupported identity transition")


def _unlink(state: State, payload: Unlink, event: Event) -> None:
    state.active(payload.kn_id)
    links = [
        item
        for item in state.links(payload.record)
        if item.kn_id == payload.kn_id and item.ended_event is None
    ]
    if not links:
        raise ValueError("cannot unlink a record without its active link")
    state.end(links[0], event)
    stated = state.classes.stated(payload.record, payload.kn_id)
    # An object always has a class, so the last one stays when its record leaves.
    if len(state.classes.held(payload.kn_id)) > len(stated):
        for statement in stated:
            state.end_class(statement, event)
            state.revise(state.objects[payload.kn_id], event.event_id)


def _restore(state: State, payload: Restore, event: Event) -> None:
    item = state.objects.get(payload.kn_id)
    if item is None or item.state != "retired" or item.successors:
        raise ValueError("only a retired object without a successor can be restored")
    state.set_status(item, "active", event.event_id)


def _retire(state: State, payload: Retire, event: Event) -> None:
    item = state.active(payload.kn_id)
    state.set_status(item, "retired", event.event_id)
    for holding in state.owned(payload.kn_id).values():
        if isinstance(holding.event.payload, Link):
            state.end(holding, event)


def _reclassify(state: State, payload: Reclassify, event: Event) -> None:
    item = state.active(payload.kn_id)
    held = state.classes.held(item.kn_id)
    if payload.added is not None and state.classes.has(item.kn_id, payload.added):
        raise ValueError(f"the object already has the class {payload.added}")
    if payload.ended is not None:
        if not state.classes.has(item.kn_id, payload.ended):
            raise ValueError(f"the object does not have the class {payload.ended}")
        if payload.added is None and state.classes.of(item.kn_id) == (payload.ended,):
            raise ValueError("a reclassification cannot end the last class of an object")
    for statement in held:
        if statement.entity_class == payload.ended:
            state.end_class(statement, event)
    if payload.added is not None:
        state.state_class(item.kn_id, payload.added, None, event)
    state.revise(item, event.event_id)


def _merge(state: State, payload: Merge, event: Event) -> None:
    item, target = state.active(payload.kn_id), state.active(payload.survivor)
    if item.kn_id == target.kn_id:
        raise ValueError("merge requires distinct active objects")
    if payload.authoritative is not None:
        _require_authority(state, payload, payload.authoritative, event.occurred_at)
    state.set_status(item, "merged", event.event_id)
    state.redirect(item, (target.kn_id,), event.event_id)
    state.revise(target, event.event_id)
    for holding in state.owned(item.kn_id).values():
        state.transfer(holding, target.kn_id, event)
    statements = [(statement, target.kn_id) for statement in state.classes.held(item.kn_id)]
    state.changed_classes(state.classes.hand_over(statements, item.kn_id, event))


def _require_authority(state: State, merge: Merge, proof: Identifier, at: datetime) -> None:
    participants = {merge.kn_id, merge.survivor}
    if proof.kn_id not in participants or not _authoritative_at(proof, at):
        raise ValueError("merge requires a current authoritative observation on a participant")
    (other,) = participants - {proof.kn_id}
    held = authoritative_holder(state, proof.namespace, proof.value, proof.issuer, at)
    if held is None or held.kn_id != other:
        raise ValueError("merge requires a shared current authoritative identifier")


def authoritative_holder(
    state: State, namespace: str, value: str, issuer: str, at: datetime
) -> Holding | None:
    """The single registered side of an authoritative merge, also during journal replay."""
    for holding in state.identifiers(namespace, value):
        known = holding.event.payload
        if (
            isinstance(known, Identifier)
            and same_issuer(namespace, known.issuer, issuer)
            and _authoritative_at(known, at)
            and holding.ended_event is None
        ):
            return holding
    return None


def _authoritative_at(identifier: Identifier, at: datetime) -> bool:
    return (
        identifier.authority == "authoritative"
        and identifier.valid_from <= at
        and (identifier.valid_to is None or at < identifier.valid_to)
    )


def _split(state: State, payload: Split, event: Event) -> None:
    item = state.active(payload.kn_id)
    if len(set(payload.successors)) != len(payload.successors) or item.kn_id in payload.successors:
        raise ValueError("split requires distinct successors")
    for key in payload.successors:
        state.active(key)
    owned = state.owned(payload.kn_id)
    assignments = {part.item_id: part.successor for part in payload.assignments}
    if len(assignments) != len(payload.assignments) or assignments.keys() != owned.keys():
        raise ValueError("split assigns each active link, identifier and attribute exactly once")
    if not set(assignments.values()) <= set(payload.successors):
        raise ValueError("split assignment targets an undeclared successor")
    state.set_status(item, "split", event.event_id)
    state.redirect(item, payload.successors, event.event_id)
    for key in payload.successors:
        state.revise(state.objects[key], event.event_id)
    links = {
        link.record: assignments[key]
        for key, holding in owned.items()
        if isinstance(link := holding.event.payload, Link)
    }
    for key, holding in owned.items():
        state.transfer(holding, assignments[key], event)
    # Without a link nothing says which successor a class belongs to.
    statements = [
        (statement, None if statement.record is None else links.get(statement.record))
        for statement in state.classes.held(item.kn_id)
    ]
    state.changed_classes(state.classes.hand_over(statements, item.kn_id, event))
