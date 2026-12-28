"""Deterministic ledger ids. The same natural key always yields the same id."""

from collections.abc import Sequence

from kn_ontology.keys import text_digest, version_digest

from kn.contracts.model import canonical
from kn.interchange.ledger.model import (
    Approval,
    Binding,
    Conflict,
    Operation,
    Plan,
    Receipt,
)
from kn.keys.registry import derive


def digest(payload: object) -> str:
    """SHA-256 of canonical JSON."""
    return version_digest(payload)


def value_text(value: object) -> str:
    """Canonical JSON for a stored comparison value, including JSON null."""
    return canonical(value)


def value_hash(text: str) -> str:
    """SHA-256 of the stored canonical JSON bytes."""
    return text_digest(text)


def _binding_key(counterpart: str, resource: str, key: str, version: str) -> str:
    fields = {"counterpart": counterpart, "resource": resource, "counterpart_key": key}
    return derive("xbinding", {**fields, "version": version}).text


def _plan_key(counterpart: str, version: str) -> str:
    return derive("xplan", {"counterpart": counterpart, "version": version}).text


def binding_id(binding: Binding) -> str:
    return _binding_key(
        binding.counterpart_id, binding.resource, binding.counterpart_key, binding.binding_version
    )


def plan_id(plan: Plan) -> str:
    """The plan version. A retry of the plan resumes under this same key."""
    return _plan_key(plan.counterpart_id, plan.plan_version)


def operation_key(operation: Operation | Receipt) -> str:
    """Resumable key for one field action. A changed payload keeps this key."""
    return derive(
        "xoperation",
        {
            "plan": _plan_key(operation.counterpart_id, operation.plan_version),
            "binding": _binding_key(
                operation.counterpart_id,
                operation.resource,
                operation.counterpart_key,
                operation.binding_version,
            ),
            "field": operation.field_id,
            "action": operation.action,
        },
    ).text


def approval_id(approval: Approval) -> str:
    return derive(
        "xapproval",
        {
            "plan": _plan_key(approval.counterpart_id, approval.plan_version),
            "decision": approval.decision,
            "approver": approval.approver,
            "approved_at": approval.approved_at.isoformat(),
            "target_sha256": approval.target_digest,
        },
    ).text


def conflict_id(conflict: Conflict) -> str:
    return derive(
        "xconflict",
        {
            "conflict_kind": conflict.kind,
            "counterpart": conflict.counterpart_id,
            "resource": conflict.resource,
            "counterpart_key": conflict.counterpart_key,
            "field": conflict.field_id,
            "opened_at": conflict.opened_at.isoformat(),
        },
    ).text


def conflict_candidate(
    *,
    counterpart: str,
    resource: str,
    key: str,
    series: str,
    field_id: str,
    kn_value: str,
    counterpart_value: str,
    last_receipt: str | None,
) -> str:
    """What a reviewer decides about: two canonical values since the last write of KN."""
    return derive(
        "xcandidate",
        {
            "counterpart": counterpart,
            "resource": resource,
            "counterpart_key": key,
            "series": series,
            "field": field_id,
            "kn_value_sha256": value_hash(kn_value),
            "counterpart_value_sha256": value_hash(counterpart_value),
            "last_receipt": last_receipt,
        },
    ).text


def receipt_id(receipt: Receipt, operation: str) -> str:
    return derive(
        "xreceipt",
        {
            "operation": operation,
            "outcome": receipt.outcome,
            "recorded_at": receipt.recorded_at.isoformat(),
        },
    ).text


def object_reference(counterpart: str, resource: str, key: str, series: str) -> str:
    """What a row cites for a counterpart object or observation that has no claim."""
    fields = {"counterpart": counterpart, "resource": resource, "counterpart_key": key}
    return derive("xobject", {**fields, "series": series}).text


def plan_reference(counterpart: str, version: str) -> str:
    """What a row cites for a value that a plan of KN wrote."""
    return _plan_key(counterpart, version)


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
