"""Turn the stated relations of a mapped record into object values, after identity resolution."""

from kn.engine.mapping.model import MappedRecord, RelationRef
from kn.evidence.values import Missing, ObjectValue
from kn.identity.matching.former import retired_object
from kn.identity.model import SourceKey
from kn.identity.state import State
from kn.identity.tracking.changes import version_position
from kn.identity.tracking.delivery import Delivery, SetItem, SetStatement, Statement


def with_relations(state: State, item: MappedRecord) -> tuple[Delivery, int]:
    """The delivery of a record with its relations, and how many have a target without an object."""
    delivery = item.delivery
    if not item.relations:
        return delivery, 0
    statements, sets = list(delivery.statements), list(delivery.sets)
    unresolved = 0
    before = version_position(state, item.delivery)
    for relation in item.relations:
        members = _targets(state, relation, before)
        if members is None:
            unresolved += 1
            if relation.observed:
                statements.append(_observed(state, relation, before))
        elif relation.many:
            sets.append(
                SetStatement(field_id=relation.field_id, locator=relation.locator, items=members)
            )
        else:
            statements.append(_one(relation, members))
    update = {"statements": tuple(statements), "sets": tuple(sets)}
    return delivery.model_copy(update=update), unresolved


def _one(relation: RelationRef, members: tuple[SetItem, ...]) -> Statement:
    """The value of a field with one target. Without a target it is stated empty."""
    if members:
        return Statement(field_id=relation.field_id, **members[0].model_dump())
    return Statement(
        field_id=relation.field_id,
        locator=relation.locator,
        revision_kind=relation.stated.get("revision_kind"),
    )


def _observed(state: State, relation: RelationRef, before: int | None) -> Statement:
    """What an observation says about a target that no current object stands for.

    It names a retired object as its source does. Any other target is unknown. Without that statement
    the new values would join the object that an earlier version named.
    """
    # All targets of a field with one value have the same key.
    target, locator = relation.targets[0]
    kn_id = retired_object(state, target, before)
    return Statement(
        field_id=relation.field_id,
        value=Missing(reason="cannot_verify") if kn_id is None else ObjectValue(kn_id=kn_id),
        original_value=target.key,
        locator=locator,
        **relation.stated,
    )


def _targets(state: State, relation: RelationRef, before: int | None) -> tuple[SetItem, ...] | None:
    """The stated targets as object values, or None when any target is not one object."""
    items: dict[str, SetItem] = {}
    for target, locator in relation.targets:
        kn_id = _linked_object(state, target, before)
        if kn_id is None:
            return None
        member = SetItem(
            value=ObjectValue(kn_id=kn_id),
            original_value=target.key,
            locator=locator,
            **relation.stated,
        )
        items.setdefault(member.item_key, member)
    return tuple(items.values())


def _linked_object(state: State, record_key: SourceKey, before: int | None) -> str | None:
    kn_id = state.link_owner(record_key, before)
    standing = () if kn_id is None else state.resolve(kn_id, before)
    return standing[0] if len(standing) == 1 else None
