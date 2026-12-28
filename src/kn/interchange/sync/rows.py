"""Ledger rows for one field write: the plan, its approval, the intent, sync state and receipt.

The rows are pure functions of the write and what the counterpart returned. `calls` decides
when they are appended.
"""

from kn.interchange.ledger.keys import digest, plan_target
from kn.interchange.ledger.model import (
    Approval,
    FieldSync,
    Operation,
    Plan,
    Provenance,
    Receipt,
    ValueHash,
)
from kn.interchange.model import InterchangeContract
from kn.interchange.sync.model import Intent, Write

_APPROVER = "sync"
_PURPOSE = "workflow"


def intent_row(catalog: InterchangeContract, provenance: Provenance, write: Write) -> Intent:
    operation = Operation(
        counterpart_id=write.binding.counterpart_id,
        plan_version=_plan_version(write),
        resource=write.binding.resource,
        class_id=write.binding.class_id,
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
        scale=write.scale,
    )


def _plan_version(write: Write) -> str:
    """One plan holds one change of one counterpart object. Its approval covers only that."""
    since = {} if write.last_receipt is None else {"last_receipt": write.last_receipt}
    return digest(
        {
            "after": write.after.digest,
            "base": write.base.digest,
            "binding": write.binding.binding_version,
            "field": write.field_id,
            "key": write.binding.counterpart_key,
            "kind": "sync-plan",
            "resource": write.binding.resource,
            **since,
        }
    )


def plan_row(intent: Intent) -> Plan:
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


def approval_row(intent: Intent, plan: Plan) -> Approval:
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


def sync_row(intent: Intent, observed: ValueHash, state: str) -> FieldSync:
    operation = intent.operation
    return FieldSync(
        counterpart_id=operation.counterpart_id,
        resource=operation.resource,
        class_id=operation.class_id,
        counterpart_key=operation.counterpart_key,
        binding_version=operation.binding_version,
        field_id=operation.field_id,
        owner=operation.owner,
        sync_state=state,
        base=intent.base,
        kn=intent.kn,
        counterpart=observed,
    )


def receipt_row(intent: Intent, observed: ValueHash, state: str, outcome: str) -> Receipt:
    operation = intent.operation
    return Receipt(
        counterpart_id=operation.counterpart_id,
        plan_version=operation.plan_version,
        resource=operation.resource,
        class_id=operation.class_id,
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
