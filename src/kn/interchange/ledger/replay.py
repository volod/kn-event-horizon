"""Project fixture rows into ledger tables. Two runs of one fixture match."""

from collections.abc import Mapping

from kn.contracts.diagnostics import ContractError
from kn.interchange.ledger.errors import LedgerError
from kn.interchange.ledger.keys import (
    approval_id,
    binding_id,
    conflict_id,
    operation_key,
    plan_id,
    receipt_id,
)
from kn.interchange.ledger.model import (
    Approval,
    Binding,
    Conflict,
    FieldOwner,
    FieldSync,
    LedgerRows,
    Operation,
    Plan,
    Provenance,
    Receipt,
    ValueHash,
    Verification,
)
from kn.interchange.ledger.refs import (
    BindingKey,
    OperationKey,
    PlanKey,
    binding_key,
    binding_map,
    operation_identity,
    operation_map,
    plan_map,
)
from kn.interchange.ledger.validate import problems
from kn.interchange.model import InterchangeContract

Row = dict[str, object]


def project(rows: LedgerRows, catalog: InterchangeContract) -> dict[str, tuple[Row, ...]]:
    """Return primary-key-ordered rows, or raise every structural diagnostic."""
    found = problems(rows, catalog)
    if found:
        raise LedgerError(found)
    bindings = binding_map(rows.bindings)
    plans = plan_map(rows.plans)
    operations = operation_map(rows.operations)
    projected = {
        "bindings": _ordered(_bindings(rows.bindings), "binding_id"),
        "field_owners": _ordered(_owners(rows.owners), "counterpart_id", "resource", "field_id"),
        "field_sync": _ordered(_sync(rows.sync, bindings), "binding_id", "field_id"),
        "plans": _ordered(_plans(rows.plans), "plan_id"),
        "plan_operations": _ordered(
            _operations(rows.operations, bindings, plans), "idempotency_key"
        ),
        "approvals": _ordered(_approvals(rows.approvals, plans), "approval_id"),
        "conflicts": _ordered(_conflicts(rows.conflicts, bindings, plans), "conflict_id"),
        "receipts": _ordered(
            _receipts(rows.receipts, bindings, plans, operations, rows.approvals, rows.conflicts),
            "receipt_id",
        ),
    }
    return projected


def _ordered(rows: list[Row], *keys: str) -> tuple[Row, ...]:
    return tuple(sorted(rows, key=lambda row: tuple(row[key] for key in keys)))


def _provenance(item: Provenance) -> Row:
    return {
        "claim_key": item.claim_key,
        "origin_uri": item.origin_uri,
        "fetched_at": item.fetched_at,
        "licence": item.licence,
        "record_version": item.record_version,
    }


def _triple(prefix: str, item: ValueHash) -> Row:
    return {
        f"{prefix}_version": item.version,
        f"{prefix}_hash": item.digest,
        f"{prefix}_value": item.value,
    }


def _optional_triple(prefix: str, item: ValueHash | None) -> Row:
    if item is None:
        return {f"{prefix}_version": None, f"{prefix}_hash": None, f"{prefix}_value": None}
    return _triple(prefix, item)


def _verification(item: Verification | None) -> Row:
    if item is None:
        return {
            "verification_ref": None,
            "verification_purpose": None,
            "verification_attribution": None,
        }
    return {
        "verification_ref": item.ref,
        "verification_purpose": item.purpose,
        "verification_attribution": item.attribution,
    }


def _bindings(rows: tuple[Binding, ...]) -> list[Row]:
    return [
        {
            "binding_id": binding_id(row),
            "counterpart_id": row.counterpart_id,
            "resource": row.resource,
            "class_id": row.class_id,
            "counterpart_key": row.counterpart_key,
            "kn_id": row.kn_id,
            "series": row.series,
            "template_key": row.template_key,
            "binding_version": row.binding_version,
            "bound_at": row.bound_at,
            "status": row.status,
            "redirect_state": row.redirect_state,
            "redirect_kn_id": row.redirect_kn_id,
            "ended_at": row.ended_at,
            "rights": row.rights,
            **_provenance(row.provenance),
        }
        for row in rows
    ]


def _owners(rows: tuple[FieldOwner, ...]) -> list[Row]:
    return [
        {
            "counterpart_id": row.counterpart_id,
            "resource": row.resource,
            "class_id": row.class_id,
            "field_id": row.field_id,
            "owner": row.owner,
            "rights": row.rights,
        }
        for row in rows
    ]


def _sync(rows: tuple[FieldSync, ...], bindings: Mapping[BindingKey, Binding]) -> list[Row]:
    return [
        {
            "binding_id": binding_id(bindings[binding_key(row)]),
            "field_id": row.field_id,
            "owner": row.owner,
            "sync_state": row.sync_state,
            **_triple("base", row.base),
            **_triple("kn", row.kn),
            **_triple("counterpart", row.counterpart),
        }
        for row in rows
    ]


def _plans(rows: tuple[Plan, ...]) -> list[Row]:
    return [
        {
            "plan_id": plan_id(row),
            "idempotency_key": plan_id(row),
            "counterpart_id": row.counterpart_id,
            "plan_version": row.plan_version,
            "status": row.status,
            "created_at": row.created_at,
            "contract_version": row.contract_version,
            "contract_digest": row.contract_digest,
            "rights": row.rights,
            **_provenance(row.provenance),
        }
        for row in rows
    ]


def _operations(
    rows: tuple[Operation, ...],
    bindings: Mapping[BindingKey, Binding],
    plans: Mapping[PlanKey, Plan],
) -> list[Row]:
    return [
        {
            "idempotency_key": operation_key(row),
            "plan_id": plan_id(plans[(row.counterpart_id, row.plan_version)]),
            "binding_id": binding_id(bindings[binding_key(row)]),
            "field_id": row.field_id,
            "action": row.action,
            "sequence": row.sequence,
            "owner": row.owner,
            "rights": row.rights,
            "before_version": row.before_version,
            "before_hash": row.before_hash,
            "after_version": row.after_version,
            "after_hash": row.after_hash,
        }
        for row in rows
    ]


def _approvals(rows: tuple[Approval, ...], plans: Mapping[PlanKey, Plan]) -> list[Row]:
    return [
        {
            "approval_id": approval_id(row),
            "plan_id": plan_id(plans[(row.counterpart_id, row.plan_version)]),
            "decision": row.decision,
            "approver": row.approver,
            "approved_at": row.approved_at,
            "purpose": row.purpose,
            "target_digest": row.target_digest,
            "rights": row.rights,
            **_provenance(row.provenance),
        }
        for row in rows
    ]


def _conflicts(
    rows: tuple[Conflict, ...],
    bindings: Mapping[BindingKey, Binding],
    plans: Mapping[PlanKey, Plan],
) -> list[Row]:
    projected = []
    for row in rows:
        other = _other_id(row, bindings)
        plan = (
            None
            if row.plan_version is None
            else plan_id(plans[(row.counterpart_id, row.plan_version)])
        )
        projected.append(
            {
                "conflict_id": conflict_id(row),
                "kind": row.kind,
                "binding_id": binding_id(bindings[binding_key_of(row)]),
                "other_binding_id": other,
                "field_id": row.field_id,
                "kn_id": row.kn_id,
                "counterpart_id": row.counterpart_id,
                "resource": row.resource,
                "class_id": row.class_id,
                "counterpart_key": row.counterpart_key,
                "opened_at": row.opened_at,
                "resolved_at": row.resolved_at,
                "plan_id": plan,
                "detail_json": row.detail,
                "rights": row.rights,
                **_provenance(row.provenance),
            }
        )
    return projected


def binding_key_of(row: Conflict) -> BindingKey:
    return (row.counterpart_id, row.resource, row.counterpart_key, row.binding_version)


def _other_id(row: Conflict, bindings: Mapping[BindingKey, Binding]) -> str | None:
    if row.other_counterpart_key is None or row.other_binding_version is None:
        return None
    key = (row.counterpart_id, row.resource, row.other_counterpart_key, row.other_binding_version)
    return binding_id(bindings[key])


def _receipts(
    rows: tuple[Receipt, ...],
    bindings: Mapping[BindingKey, Binding],
    plans: Mapping[PlanKey, Plan],
    operations: Mapping[OperationKey, Operation],
    approvals: tuple[Approval, ...],
    conflicts: tuple[Conflict, ...],
) -> list[Row]:
    approval_ids = {(row.counterpart_id, row.plan_version): approval_id(row) for row in approvals}
    projected = []
    for row in rows:
        operation = operations[operation_identity(row)]
        key = operation_key(operation)
        projected.append(_receipt_row(row, bindings, plans, approval_ids, conflicts, key))
    return projected


def _receipt_row(
    row: Receipt,
    bindings: Mapping[BindingKey, Binding],
    plans: Mapping[PlanKey, Plan],
    approval_ids: Mapping[tuple[str, str], str],
    conflicts: tuple[Conflict, ...],
    key: str,
) -> Row:
    binding = bindings[binding_key(row)]
    return {
        "receipt_id": receipt_id(row, key),
        "idempotency_key": key,
        "plan_id": plan_id(plans[(row.counterpart_id, row.plan_version)]),
        "approval_id": approval_ids[(row.counterpart_id, row.plan_version)],
        "binding_id": binding_id(binding),
        "conflict_id": _conflict_id(row, conflicts),
        "kn_id": binding.kn_id,
        "counterpart_id": row.counterpart_id,
        "resource": row.resource,
        "class_id": row.class_id,
        "counterpart_key": row.counterpart_key,
        "field_id": row.field_id,
        "owner": row.owner,
        "action": row.action,
        "outcome": row.outcome,
        "sync_state": row.sync_state,
        "binding_version": row.binding_version,
        **_triple("base", row.base),
        **_triple("kn", row.kn),
        **_triple("counterpart", row.counterpart),
        **_optional_triple("written", row.written),
        **_optional_triple("read_back", row.read_back),
        "recorded_at": row.recorded_at,
        "rights": row.rights,
        "contract_version": row.contract_version,
        "contract_digest": row.contract_digest,
        **_provenance(row.provenance),
        **_verification(row.verification),
        "loss_kind": row.loss_kind,
    }


def _conflict_id(row: Receipt, conflicts: tuple[Conflict, ...]) -> str | None:
    if row.conflict_opened_at is None:
        return None
    for item in conflicts:
        if (
            item.kind == row.conflict_kind
            and item.field_id == row.conflict_field_id
            and item.opened_at == row.conflict_opened_at
            and item.counterpart_id == row.counterpart_id
            and item.resource == row.resource
            and item.counterpart_key == row.counterpart_key
        ):
            return conflict_id(item)
    raise LedgerError((ContractError(("receipts",), "reference", "cite a conflict in this batch"),))
