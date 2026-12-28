"""Send one field write and recover it by reading the counterpart.

Sessions in other processes may perform the same write. The intent append is the claim on the
call: only the caller whose append stored the intent sends. A receipt is appended under the
journal lock only when the operation has none, so a second reader returns the first receipt.
"""

import json
import logging
from collections.abc import Sequence

from kn.interchange.ledger.keys import value_hash, value_text
from kn.interchange.ledger.model import (
    Operation,
    Provenance,
    Receipt,
    ValueHash,
)
from kn.interchange.ledger.refs import operation_identity
from kn.interchange.model import InterchangeContract
from kn.interchange.sync.compare import comparison_state
from kn.interchange.sync.echo import echoes
from kn.interchange.sync.errors import refuse
from kn.interchange.sync.journal import Event, Journal
from kn.interchange.sync.model import Counterpart, Intent, Write
from kn.interchange.sync.rows import approval_row, intent_row, plan_row, receipt_row, sync_row

logger = logging.getLogger(__name__)

_READ_VERSION = "read"


def perform(
    journal: Journal,
    catalog: InterchangeContract,
    provenance: Provenance,
    counterpart: Counterpart,
    write: Write,
) -> Receipt:
    """Send `write` once. A later call with the same plan reads the counterpart instead."""
    if write.owner != "kn":
        raise refuse("ownership", "write only a kn-owned field")
    intent = intent_row(catalog, provenance, write)
    stored = _receipt_for(journal, intent.operation)
    if stored is not None:
        return stored
    if _intent_for(journal, intent.operation) is None:
        _require_scale(write.scale)
        if _begin(journal, intent):
            _send(counterpart, intent)
    else:
        intent = _intent_for(journal, intent.operation) or intent
    return _finish(journal, catalog, counterpart, intent)


def started(
    journal: Journal, catalog: InterchangeContract, provenance: Provenance, write: Write
) -> bool:
    """True when the intent of `write` is durable, so its value may already be in place."""
    return _intent_for(journal, intent_row(catalog, provenance, write).operation) is not None


def recover(
    journal: Journal, catalog: InterchangeContract, counterpart: Counterpart
) -> tuple[Receipt, ...]:
    """Finish every intent that has no receipt. Each one is read, not sent again."""
    finished = []
    for intent in _intents(journal):
        if _receipt_for(journal, intent.operation) is not None:
            continue
        finished.append(_finish(journal, catalog, counterpart, intent))
    if finished:
        logger.info(
            "recovered exchange ledger counterpart=%s receipts=%s",
            journal.counterpart_id,
            len(finished),
        )
    return tuple(finished)


def _begin(journal: Journal, intent: Intent) -> int:
    """Store the plan and intent. Zero means another session stored them first."""
    plan = plan_row(intent)
    return journal.append(
        (
            ("plan", plan),
            ("operation", intent.operation),
            ("approval", approval_row(intent, plan)),
            ("intent", intent),
        )
    )


def _send(counterpart: Counterpart, intent: Intent) -> None:
    operation = intent.operation
    counterpart.write(
        operation.resource,
        operation.counterpart_key,
        operation.field_id,
        intent.intended.value,
    )


def _finish(
    journal: Journal, catalog: InterchangeContract, counterpart: Counterpart, intent: Intent
) -> Receipt:
    operation = intent.operation
    observed = _observed(
        intent,
        counterpart.read(operation.resource, operation.counterpart_key, operation.field_id),
    )
    landed = _landed(catalog, operation.field_id, intent.intended, observed, intent.scale)
    state = (
        "in_sync"
        if landed
        else comparison_state(intent.base.value, intent.kn.value, observed.value)
    )
    sync = sync_row(intent, observed, state)
    outcome = "read_back_equal" if landed else "read_back_differs"
    receipt = receipt_row(intent, observed, state, outcome)
    with journal.locked() as locked:
        stored = _receipt_in(locked.events, operation)
        if stored is not None:
            return stored
        locked.append((("sync", sync), ("receipt", receipt)))
    return receipt


def _landed(
    catalog: InterchangeContract,
    field_id: str,
    intended: ValueHash,
    observed: ValueHash,
    scale: int | None,
) -> bool:
    """The counterpart holds the written value, perhaps rounded to the declared scale."""
    if observed == intended:
        return True
    spec = catalog.fields_by_id.get(field_id)
    return echoes(
        json.loads(intended.value),
        json.loads(observed.value),
        value_kind=None if spec is None else spec.value_kind,
        unit=None if spec is None else spec.unit,
        scale=scale,
    )


def _require_scale(scale: int | None) -> None:
    if scale is None:
        return
    if isinstance(scale, bool) or not isinstance(scale, int) or scale < 0:
        raise refuse("key", "declare a scale of zero or more")


def _observed(intent: Intent, raw: str) -> ValueHash:
    try:
        text = value_text(json.loads(raw))
    except (json.JSONDecodeError, TypeError, ValueError):
        raise refuse("hash", "read a JSON value") from None
    if text == intent.intended.value:
        return intent.intended
    if text == intent.base.value:
        return intent.base
    if text == intent.kn.value:
        return intent.kn
    return ValueHash(_READ_VERSION, value_hash(text), text)


def _intents(journal: Journal) -> tuple[Intent, ...]:
    return tuple(
        body for kind, body in journal.read() if kind == "intent" and isinstance(body, Intent)
    )


def _intent_for(journal: Journal, operation: Operation) -> Intent | None:
    identity = operation_identity(operation)
    return next(
        (item for item in _intents(journal) if operation_identity(item.operation) == identity),
        None,
    )


def _receipt_for(journal: Journal, operation: Operation) -> Receipt | None:
    return _receipt_in(journal.read(), operation)


def _receipt_in(events: Sequence[Event], operation: Operation) -> Receipt | None:
    identity = operation_identity(operation)
    for kind, body in events:
        if kind == "receipt" and isinstance(body, Receipt) and operation_identity(body) == identity:
            return body
    return None
