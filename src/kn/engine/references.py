"""Object values that a source states as a record of its own, resolved to objects of this instance."""

from kn.engine.mapping.model import MappedRecord
from kn.evidence.values import ObjectValue
from kn.identity.matching.former import closed_by_retirement
from kn.identity.model import SourceKey
from kn.identity.state import State
from kn.identity.tracking.changes import delivery_position
from kn.identity.tracking.delivery import Delivery


class UnknownObject(ValueError):
    """A stated object value names a record without an object in this instance."""


class MissingRecordedObject(UnknownObject):
    """An object of a delivery already in the journal cannot be resolved again."""


def with_objects(state: State, item: MappedRecord) -> Delivery:
    """The delivery with the object of this instance beside each object value of another one."""
    if not item.objects:
        return item.delivery
    records = {reference.field_id: reference.record for reference in item.objects}
    before = delivery_position(state, item.delivery)
    statements = []
    for statement in item.delivery.statements:
        if (record := records.get(statement.field_id)) is not None:
            kn_id = stated_object(state, record, before)
            if kn_id is None:
                error = UnknownObject if before is None else MissingRecordedObject
                raise error(f"{statement.field_id} names an unknown object")
            statement = statement.model_copy(update={"resolved": ObjectValue(kn_id=kn_id)})
        statements.append(statement)
    return item.delivery.model_copy(update={"statements": tuple(statements)})


def stated_object(state: State, record: SourceKey, before: int | None) -> str | None:
    """The object that a record belongs to, or belonged to just before a journal position.

    A retired object keeps its record here, although retiring ends the link. A record that a person
    unlinked names no object. An import that stopped can have a version older than the first link of
    the record that its value names: that link then gives the object, so each replay finds the same.
    """
    links = state.links(record)
    earlier = [item for item in links if before is None or item.event.sequence < before]
    if not earlier:
        return links[0].owner_before(0) if links else None
    last = earlier[-1]
    ended = last.ended_sequence
    if ended is not None and (before is None or ended < before):
        return last.kn_id if closed_by_retirement(state, last) else None
    return last.kn_id if before is None else last.owner_before(before)
