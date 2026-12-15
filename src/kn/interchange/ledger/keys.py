"""Deterministic ledger ids. The same natural key always yields the same digest."""

import hashlib
from collections.abc import Sequence

from kn.contracts.model import canonical
from kn.interchange.ledger.model import (
    Approval,
    Binding,
    Conflict,
    Operation,
    Plan,
    Receipt,
)


def digest(payload: object) -> str:
    """SHA-256 of canonical JSON."""
    return hashlib.sha256(canonical(payload).encode("ascii")).hexdigest()


def value_text(value: object) -> str:
    """Canonical JSON for a stored comparison value, including JSON null."""
    return canonical(value)


def value_hash(text: str) -> str:
    """SHA-256 of the stored canonical JSON bytes."""
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def binding_id(binding: Binding) -> str:
    return digest(
        {
            "binding_version": binding.binding_version,
            "counterpart_id": binding.counterpart_id,
            "counterpart_key": binding.counterpart_key,
            "kind": "binding",
            "resource": binding.resource,
        }
    )


def plan_id(plan: Plan) -> str:
    return digest(
        {
            "counterpart_id": plan.counterpart_id,
            "kind": "plan",
            "plan_version": plan.plan_version,
        }
    )


def plan_key(plan: Plan) -> str:
    """Resumable key for a plan retry. It identifies the plan version."""
    return digest(
        {
            "counterpart_id": plan.counterpart_id,
            "kind": "plan-key",
            "plan_version": plan.plan_version,
        }
    )


def operation_key(operation: Operation) -> str:
    """Resumable key for one field action. A changed payload keeps this key."""
    return digest(
        {
            "action": operation.action,
            "binding_version": operation.binding_version,
            "counterpart_id": operation.counterpart_id,
            "counterpart_key": operation.counterpart_key,
            "field_id": operation.field_id,
            "kind": "operation",
            "plan_version": operation.plan_version,
            "resource": operation.resource,
        }
    )


def approval_id(approval: Approval) -> str:
    return digest(
        {
            "approved_at": approval.approved_at.isoformat(),
            "approver": approval.approver,
            "counterpart_id": approval.counterpart_id,
            "decision": approval.decision,
            "kind": "approval",
            "plan_version": approval.plan_version,
            "target_digest": approval.target_digest,
        }
    )


def conflict_id(conflict: Conflict) -> str:
    return digest(
        {
            "counterpart_id": conflict.counterpart_id,
            "counterpart_key": conflict.counterpart_key,
            "field_id": conflict.field_id,
            "kind": conflict.kind,
            "opened_at": conflict.opened_at.isoformat(),
            "resource": conflict.resource,
        }
    )


def receipt_id(receipt: Receipt, operation: str) -> str:
    return digest(
        {
            "idempotency_key": operation,
            "kind": "receipt",
            "outcome": receipt.outcome,
            "recorded_at": receipt.recorded_at.isoformat(),
        }
    )


def plan_target(plan: Plan, operations: Sequence[Operation]) -> str:
    """Digest an approval binds. It covers the plan header and each field action."""
    selected = [
        item
        for item in operations
        if item.counterpart_id == plan.counterpart_id and item.plan_version == plan.plan_version
    ]
    selected.sort(key=lambda item: (item.sequence, item.field_id))
    return digest(
        {
            "contract_digest": plan.contract_digest,
            "contract_version": plan.contract_version,
            "counterpart_id": plan.counterpart_id,
            "operations": [
                {
                    "action": item.action,
                    "after_hash": item.after_hash,
                    "after_version": item.after_version,
                    "before_hash": item.before_hash,
                    "before_version": item.before_version,
                    "binding_version": item.binding_version,
                    "counterpart_key": item.counterpart_key,
                    "field_id": item.field_id,
                    "resource": item.resource,
                    "sequence": item.sequence,
                }
                for item in selected
            ],
            "plan_version": plan.plan_version,
        }
    )
