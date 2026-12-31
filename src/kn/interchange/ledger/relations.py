"""Conflicts and receipts cite bindings, plans and operations already in the batch."""

from collections.abc import Mapping

from kn.contracts.diagnostics import ContractError, Location
from kn.interchange.ledger.checks import (
    complete,
    conflict_kind,
    counterpart,
    detail,
    hashed,
    instant,
    loss,
    object_field,
    outcome,
    problem,
    provenance,
    rights,
    subject_id,
    sync_state,
    verification,
    version,
)
from kn.interchange.ledger.model import (
    OBJECT_FIELD,
    Approval,
    Binding,
    Conflict,
    FieldSync,
    Operation,
    Plan,
    Receipt,
)
from kn.interchange.ledger.refs import (
    BindingKey,
    ConflictKey,
    OperationKey,
    PlanKey,
    binding_key,
    bound_class,
    conflict_identity,
    contract_ref,
    field_ref,
    mapped_ref,
    operation_identity,
    same_version,
)
from kn.interchange.model import InterchangeContract


def conflict_problems(
    rows: tuple[Conflict, ...],
    catalog: InterchangeContract,
    bindings: dict[BindingKey, Binding],
    plans: dict[PlanKey, Plan],
) -> list[ContractError]:
    found: list[ContractError] = []
    seen: set[ConflictKey] = set()
    open_keys: set[tuple[str, str, str, str, str]] = set()
    for index, row in enumerate(rows):
        path: Location = ("conflicts", index)
        found.extend(_conflict(row, path, catalog, bindings, plans))
        identity = conflict_identity(
            row.kind,
            row.counterpart_id,
            row.resource,
            row.counterpart_key,
            row.field_id,
            row.opened_at.isoformat(),
        )
        if identity in seen:
            found.append(problem(path, "duplicate", "keep one conflict for this opening"))
        seen.add(identity)
        if row.resolved_at is None:
            open_key = identity[:5]
            if open_key in open_keys:
                found.append(problem(path, "duplicate", "keep one open conflict for this field"))
            open_keys.add(open_key)
    return found


def _conflict(
    row: Conflict,
    path: Location,
    catalog: InterchangeContract,
    bindings: dict[BindingKey, Binding],
    plans: dict[PlanKey, Plan],
) -> list[ContractError]:
    found = conflict_kind(row.kind, (*path, "kind"))
    found.extend(counterpart(row.counterpart_id, (*path, "counterpart_id")))
    found.extend(mapped_ref(row.resource, row.class_id, catalog, path))
    found.extend(complete(row.counterpart_key, (*path, "counterpart_key")))
    found.extend(object_field(row.kind, row.field_id, (*path, "field_id")))
    if row.field_id != OBJECT_FIELD:
        found.extend(field_ref(row.class_id, row.field_id, catalog, (*path, "field_id")))
    found.extend(subject_id(row.kn_id, (*path, "kn_id")))
    found.extend(version(row.binding_version, (*path, "binding_version")))
    found.extend(_cited_binding(row, path, bindings))
    found.extend(_other_binding(row, path, bindings))
    found.extend(instant(row.opened_at, (*path, "opened_at")))
    if row.resolved_at is not None:
        found.extend(instant(row.resolved_at, (*path, "resolved_at")))
    found.extend(_plan_cite(row.counterpart_id, row.plan_version, path, plans))
    found.extend(detail(row.detail, (*path, "detail")))
    found.extend(rights(row.rights, (*path, "rights")))
    found.extend(provenance(row.provenance, (*path, "provenance")))
    return found


def _cited_binding(
    row: Conflict, path: Location, bindings: dict[BindingKey, Binding]
) -> list[ContractError]:
    key = (row.counterpart_id, row.resource, row.counterpart_key, row.binding_version)
    binding = bindings.get(key)
    found = bound_class(row.class_id, binding, path)
    if binding is not None and binding.kn_id != row.kn_id:
        found.append(problem((*path, "kn_id"), "reference", "use the binding KN ID"))
    return found


def _other_binding(
    row: Conflict, path: Location, bindings: dict[BindingKey, Binding]
) -> list[ContractError]:
    other = (row.other_counterpart_key, row.other_binding_version)
    if row.kind == "duplicate_binding":
        if row.other_counterpart_key is None or row.other_binding_version is None:
            return [problem(path, "reference", "name both bindings of a duplicate")]
    elif any(item is not None for item in other):
        return [problem(path, "reference", "reserve the second binding for a duplicate")]
    else:
        return []
    key = (row.counterpart_id, row.resource, row.other_counterpart_key, row.other_binding_version)
    if key not in bindings or key == (
        row.counterpart_id,
        row.resource,
        row.counterpart_key,
        row.binding_version,
    ):
        return [problem(path, "reference", "cite a second binding in this batch")]
    return bound_class(row.class_id, bindings[key], path)


def _plan_cite(
    counterpart_id: str,
    plan_version: str | None,
    path: Location,
    plans: dict[PlanKey, Plan],
) -> list[ContractError]:
    if plan_version is None:
        return []
    if (counterpart_id, plan_version) not in plans:
        return [problem(path, "reference", "cite a plan in this batch")]
    return version(plan_version, (*path, "plan_version"))


def receipt_problems(
    rows: tuple[Receipt, ...],
    catalog: InterchangeContract,
    bindings: dict[BindingKey, Binding],
    sync: Mapping[OperationKey, FieldSync],
    plans: dict[PlanKey, Plan],
    operations: dict[OperationKey, Operation],
    approvals: dict[PlanKey, Approval],
    conflicts: dict[ConflictKey, Conflict],
) -> list[ContractError]:
    found: list[ContractError] = []
    seen: set[OperationKey] = set()
    for index, row in enumerate(rows):
        path: Location = ("receipts", index)
        found.extend(
            _receipt(row, path, catalog, bindings, sync, plans, operations, approvals, conflicts)
        )
        identity = operation_identity(row)
        if identity in seen:
            found.append(problem(path, "duplicate", "keep one receipt for this operation"))
        seen.add(identity)
    return found


def _receipt(
    row: Receipt,
    path: Location,
    catalog: InterchangeContract,
    bindings: dict[BindingKey, Binding],
    sync: Mapping[OperationKey, FieldSync],
    plans: dict[PlanKey, Plan],
    operations: dict[OperationKey, Operation],
    approvals: dict[PlanKey, Approval],
    conflicts: dict[ConflictKey, Conflict],
) -> list[ContractError]:
    binding = bindings.get(binding_key(row))
    # A later write or edit replaces the sync row of the field, but not what this receipt recorded.
    state = sync.get(operation_identity(row))
    plan = plans.get((row.counterpart_id, row.plan_version))
    operation = operations.get(operation_identity(row))
    found = _receipt_refs(row, path, catalog, binding, state, plan, operation, approvals)
    if state is not None:
        found.extend(same_version(row.base, state.base, (*path, "base"), "base"))
        found.extend(same_version(row.kn, state.kn, (*path, "kn"), "KN"))
        found.extend(
            same_version(row.counterpart, state.counterpart, (*path, "counterpart"), "counterpart")
        )
        if row.sync_state != state.sync_state:
            found.append(problem((*path, "sync_state"), "version", "copy the stored sync state"))
    if operation is not None and row.written is not None:
        found.extend(_written(row, operation, path))
    found.extend(_conflict_cite(row, path, conflicts))
    return found


def _receipt_refs(
    row: Receipt,
    path: Location,
    catalog: InterchangeContract,
    binding: Binding | None,
    state: FieldSync | None,
    plan: Plan | None,
    operation: Operation | None,
    approvals: dict[PlanKey, Approval],
) -> list[ContractError]:
    found: list[ContractError] = []
    if binding is None or state is None or plan is None or operation is None:
        found.append(problem(path, "reference", "cite a binding, sync row, plan and operation"))
    if binding is not None:
        found.extend(bound_class(row.class_id, binding, path))
    if plan is not None and plan.status not in {"approved", "applied"}:
        found.append(problem(path, "approval", "record a receipt on an approved plan"))
    if plan is not None and (row.counterpart_id, row.plan_version) not in approvals:
        found.append(problem(path, "approval", "cite the plan approval"))
    found.extend(field_ref(row.class_id, row.field_id, catalog, (*path, "field_id")))
    found.extend(outcome(row.outcome, (*path, "outcome")))
    found.extend(sync_state(row.sync_state, (*path, "sync_state")))
    found.extend(hashed(row.base, (*path, "base")))
    found.extend(hashed(row.kn, (*path, "kn")))
    found.extend(hashed(row.counterpart, (*path, "counterpart")))
    if row.written is not None:
        found.extend(hashed(row.written, (*path, "written")))
    if row.read_back is not None:
        found.extend(hashed(row.read_back, (*path, "read_back")))
    found.extend(instant(row.recorded_at, (*path, "recorded_at")))
    found.extend(rights(row.rights, (*path, "rights")))
    found.extend(contract_ref(row.contract_version, row.contract_digest, catalog, path))
    found.extend(provenance(row.provenance, (*path, "provenance")))
    found.extend(verification(row.verification, (*path, "verification")))
    found.extend(loss(row.loss_kind, (*path, "loss_kind")))
    if operation is not None and (row.action != operation.action or row.owner != operation.owner):
        found.append(problem(path, "version", "copy the operation action and owner"))
    return found


def _written(row: Receipt, operation: Operation, path: Location) -> list[ContractError]:
    written = row.written
    assert written is not None
    if written.version != operation.after_version or written.digest != operation.after_hash:
        return [
            problem((*path, "written"), "version", "match the written version to the operation")
        ]
    return []


def _conflict_cite(
    row: Receipt, path: Location, conflicts: dict[ConflictKey, Conflict]
) -> list[ContractError]:
    cited = (row.conflict_kind, row.conflict_field_id, row.conflict_opened_at)
    if row.outcome == "conflict":
        if any(item is None for item in cited):
            return [problem(path, "reference", "cite the conflict this receipt records")]
    elif any(item is not None for item in cited):
        return [problem(path, "reference", "cite a conflict only for a conflict outcome")]
    else:
        return []
    assert row.conflict_kind is not None
    assert row.conflict_field_id is not None
    assert row.conflict_opened_at is not None
    identity = conflict_identity(
        row.conflict_kind,
        row.counterpart_id,
        row.resource,
        row.counterpart_key,
        row.conflict_field_id,
        row.conflict_opened_at.isoformat(),
    )
    if identity not in conflicts:
        return [problem(path, "reference", "cite a conflict in this batch")]
    return []
