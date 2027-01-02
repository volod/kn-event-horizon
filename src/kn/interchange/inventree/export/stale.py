"""Compare a field with its plan before apply replaces it.

A plan shows the value that each update replaces. An owner can change that value before the plan is
applied, or move the object that holds it (`moved`). InvenTree offers no conditional write, so apply
reads both right before it sends.
"""

import json
from dataclasses import dataclass
from typing import Literal

from kn.interchange.inventree.export.model import FieldChange, ObjectChange
from kn.interchange.inventree.export.place import Placed, Writer
from kn.interchange.inventree.export.shapes import holds
from kn.interchange.ledger.keys import value_text
from kn.interchange.sync.model import Write
from kn.interchange.sync.session import Session

# send: the plan still describes the field. held: it already has KN's value. changed: neither.
type Standing = Literal["send", "held", "changed"]


@dataclass(frozen=True, slots=True)
class ChangedField:
    """A field that apply left alone, because it changed since the plan. It names no value."""

    resource: str
    counterpart_key: str
    kn_id: str
    series: str
    field_id: str


def standing(
    session: Session,
    writer: Writer,
    placed: Placed,
    item: ObjectChange,
    field: FieldChange,
    write: Write,
) -> Standing:
    """What to do with one planned write. A new object needs no check: this apply has made it."""
    if placed.created:
        return "send"
    found = _compared(session, writer, placed, item, field)
    if found != "send" and session.started(write):
        # An earlier apply that stopped, or another session, has sent this value. `perform` finishes
        # it from its intent. The intent is durable before the call, so it is looked up after the read.
        return "send"
    return found


def _compared(
    session: Session, writer: Writer, placed: Placed, item: ObjectChange, field: FieldChange
) -> Standing:
    if item.action == "update" and writer.moved(placed.binding):
        return "changed"
    shown = value_text(field.before)
    key = placed.binding.counterpart_key
    current = writer.current(item.resource, key, field.field_id, shown)
    if current == shown:
        return "send"
    if not holds(session.catalog, field.field_id, field.after, json.loads(current), field.scale):
        return "changed"
    # The body of a create that stopped holds the value already. Its write gives the receipt.
    return "send" if item.action == "create" else "held"


def changed_field(item: ObjectChange, placed: Placed, field: FieldChange) -> ChangedField:
    return ChangedField(
        item.resource, placed.binding.counterpart_key, item.kn_id, item.series, field.field_id
    )
