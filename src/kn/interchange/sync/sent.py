"""The values that KN may have left in a field of the counterpart, from the exchange journal.

An intent is durable before its call and a receipt follows the read-back. An apply that stops between
them leaves an intent alone, and an identity change can refuse its plan for good. Such a write may or
may not be in place, so the write before it counts as well.
"""

import json
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from kn.interchange.ledger.keys import value_text
from kn.interchange.ledger.model import Operation, Receipt, ValueHash
from kn.interchange.ledger.refs import operation_identity
from kn.interchange.sync.journal import Event
from kn.interchange.sync.model import Intent
from kn.interchange.sync.receipts import FieldTarget, arrived

_NOTHING = "null"


@dataclass(frozen=True, slots=True)
class Sent:
    """One value, and whether the counterpart answered with anything but the value it replaced."""

    value: object
    recorded_at: datetime
    confirmed: bool


type SentValues = Mapping[FieldTarget, tuple[Sent, ...]]


@dataclass(frozen=True, slots=True)
class _Write:
    sent: Sent
    base: ValueHash


def sent_values(events: Sequence[Event], until: datetime | None = None) -> SentValues:
    """For each field, KN's writes by an instant: the newest first, back to a confirmed one.

    A first write that is not confirmed is followed by the empty value that it was to replace.
    """
    writes: dict[FieldTarget, dict[object, _Write]] = {}
    for _, body in events:
        found = _write(body)
        if found is None or (until is not None and found[1].sent.recorded_at > until):
            continue
        operation, write = found
        target = (operation.resource, operation.counterpart_key, operation.field_id)
        # A receipt takes the place of its intent, also when a later write came between them.
        writes.setdefault(target, {})[operation_identity(operation)] = write
    return {target: tuple(_possible(tuple(held.values()))) for target, held in writes.items()}


def keeps(sent: Sequence[Sent], value: object) -> bool:
    """KN's last write is in place and holds this value, so the field needs no read."""
    return bool(sent) and sent[0].confirmed and value_text(sent[0].value) == value_text(value)


def _write(body: object) -> tuple[Operation | Receipt, _Write] | None:
    if isinstance(body, Intent):
        value = json.loads(body.intended.value)
        return body.operation, _Write(Sent(value, body.recorded_at, False), body.base)
    if isinstance(body, Receipt) and body.written is not None:
        value = json.loads(body.written.value)
        return body, _Write(Sent(value, body.recorded_at, arrived(body)), body.base)
    return None


def _possible(writes: tuple[_Write, ...]) -> Iterator[Sent]:
    for write in reversed(writes):
        yield write.sent
        if write.sent.confirmed:
            return
    if writes[0].base.value == _NOTHING:
        yield replace(writes[0].sent, value=None)
