"""Send one field write and recover it by reading the counterpart."""

import json
import logging

from kn.interchange.ledger.keys import digest, plan_target, value_hash, value_text
from kn.interchange.ledger.model import (
    Approval,
    FieldSync,
    Operation,
    Plan,
    Provenance,
    Receipt,
    ValueHash,
)
from kn.interchange.ledger.refs import operation_identity
from kn.interchange.model import InterchangeContract
from kn.interchange.sync.compare import comparison_state
from kn.interchange.sync.errors import refuse
from kn.interchange.sync.journal import Journal
from kn.interchange.sync.model import Counterpart, Intent, Write

logger = logging.getLogger(__name__)

_APPROVER = "sync"
_PURPOSE = "workflow"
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
    intent = _intent(catalog, provenance, write)
    stored = _receipt_for(journal, intent.operation)
    if stored is not None:
        return stored
    if _intent_for(journal, intent.operation) is None:
        _begin(journal, intent)
        _send(counterpart, intent)
    else:
        intent = _intent_for(journal, intent.operation) or intent
    return _finish(journal, counterpart, intent)


def recover(journal: Journal, counterpart: Counterpart) -> tuple[Receipt, ...]:
    """Finish every intent that has no receipt. Each one is read, not sent again."""
    finished = []
    for intent in _intents(journal):
        if _receipt_for(journal, intent.operation) is not None:
            continue
        finished.append(_finish(journal, counterpart, intent))
    if finished:
        logger.info(
            "recovered exchange ledger counterpart=%s receipts=%s",
            journal.counterpart_id,
            len(finished),
        )
    return tuple(finished)


def _intent(catalog: InterchangeContract, provenance: Provenance, write: Write) -> Intent:
    operation = Operation(
        counterpart_id=write.binding.counterpart_id,
        plan_version=_plan_version(write),
        resource=write.binding.resource,
        counterpart_key=write.binding.counterpart_key,
        binding_version=write.binding.binding_version,
        field_id=write.field_id,
        action="update",
        sequence=1,
        owner=write.owner,
        rights=write.rights,
        before_version=write.base.version,
        before_hash=write.base.digest,
        after_version=write.after.version,
        after_hash=write.after.digest,
    )
    return Intent(
        operation=operation,
        base=write.base,
        kn=write.after,
        intended=write.after,
        provenance=provenance,
        rights=write.rights,
        contract_version=catalog.version,
        contract_digest=catalog.digest,
        recorded_at=write.recorded_at,
    )


def _plan_version(write: Write) -> str:
    return digest(
        {
            "after": write.after.digest,
            "base": write.base.digest,
            "binding": write.binding.binding_version,
            "field": write.field_id,
            "kind": "sync-plan",
            "resource": write.binding.resource,
        }
    )


def _begin(journal: Journal, intent: Intent) -> None:
    plan = _plan(intent)
    journal.append(
        (
            ("plan", plan),
            ("operation", intent.operation),
            ("approval", _approval(intent, plan)),
            ("intent", intent),
        )
    )


def _plan(intent: Intent) -> Plan:
    operation = intent.operation
    return Plan(
        counterpart_id=operation.counterpart_id,
        plan_version=operation.plan_version,
        status="approved",
        created_at=intent.recorded_at,
        contract_version=intent.contract_version,
        contract_digest=intent.contract_digest,
        rights=intent.rights,
        provenance=intent.provenance,
    )


def _approval(intent: Intent, plan: Plan) -> Approval:
    return Approval(
        counterpart_id=plan.counterpart_id,
        plan_version=plan.plan_version,
        decision="approved",
        approver=_APPROVER,
        approved_at=intent.recorded_at,
        purpose=_PURPOSE,
        target_digest=plan_target(plan, (intent.operation,)),
        rights=intent.rights,
        provenance=intent.provenance,
    )


def _send(counterpart: Counterpart, intent: Intent) -> None:
    operation = intent.operation
    counterpart.write(
        operation.resource,
        operation.counterpart_key,
        operation.field_id,
        intent.intended.value,
    )


def _finish(journal: Journal, counterpart: Counterpart, intent: Intent) -> Receipt:
    operation = intent.operation
    observed = _observed(
        intent,
        counterpart.read(operation.resource, operation.counterpart_key, operation.field_id),
    )
    state = comparison_state(intent.base.value, intent.kn.value, observed.value)
    sync = _sync(intent, observed, state)
    outcome = "read_back_equal" if observed == intent.intended else "read_back_differs"
    receipt = _receipt(intent, observed, state, outcome)
    journal.append((("sync", sync), ("receipt", receipt)))
    return receipt


def _sync(intent: Intent, observed: ValueHash, state: str) -> FieldSync:
    operation = intent.operation
    return FieldSync(
        counterpart_id=operation.counterpart_id,
        resource=operation.resource,
        counterpart_key=operation.counterpart_key,
        binding_version=operation.binding_version,
        field_id=operation.field_id,
        owner=operation.owner,
        sync_state=state,
        base=intent.base,
        kn=intent.kn,
        counterpart=observed,
    )


def _receipt(intent: Intent, observed: ValueHash, state: str, outcome: str) -> Receipt:
    operation = intent.operation
    return Receipt(
        counterpart_id=operation.counterpart_id,
        plan_version=operation.plan_version,
        resource=operation.resource,
        counterpart_key=operation.counterpart_key,
        binding_version=operation.binding_version,
        field_id=operation.field_id,
        owner=operation.owner,
        action=operation.action,
        outcome=outcome,
        sync_state=state,
        base=intent.base,
        kn=intent.kn,
        counterpart=observed,
        written=intent.intended,
        read_back=observed,
        recorded_at=intent.recorded_at,
        rights=intent.rights,
        contract_version=intent.contract_version,
        contract_digest=intent.contract_digest,
        provenance=intent.provenance,
        verification=None,
        loss_kind=None,
        conflict_kind=None,
        conflict_field_id=None,
        conflict_opened_at=None,
    )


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
    identity = operation_identity(operation)
    for kind, body in journal.read():
        if kind == "receipt" and isinstance(body, Receipt) and operation_identity(body) == identity:
            return body
    return None
