"""Cross-row ledger rules. Sync actions and counterpart calls stay out of this module."""

from kn.contracts.diagnostics import ContractError, Location
from kn.interchange.ledger.checks import (
    action,
    binding_shape,
    complete,
    counterpart,
    counterpart_resource,
    decision,
    digest,
    hashed,
    instant,
    member,
    owner,
    plan_status,
    problem,
    provenance,
    rights,
    sync_state,
    token,
    version,
)
from kn.interchange.ledger.keys import plan_target
from kn.interchange.ledger.model import (
    VERIFICATION_PURPOSES,
    Approval,
    Binding,
    FieldOwner,
    FieldSync,
    LedgerRows,
    Operation,
    Plan,
)
from kn.interchange.ledger.refs import (
    FieldKey,
    SyncKey,
    approval_map,
    binding_key,
    binding_map,
    bound_class,
    conflict_map,
    contract_ref,
    declared_owner,
    field_ref,
    mapped_ref,
    operation_identity,
    operation_map,
    owner_map,
    plan_map,
    sync_key,
    sync_map,
)
from kn.interchange.ledger.relations import conflict_problems, receipt_problems
from kn.interchange.ledger.series import binding_series
from kn.interchange.model import InterchangeContract

BindingKey = tuple[str, str, str, str]
PlanKey = tuple[str, str]
OperationKey = tuple[str, str, str, str, str, str]


def problems(rows: LedgerRows, catalog: InterchangeContract) -> list[ContractError]:
    """Every structural problem in the batch. An empty list is replayable."""
    bindings = _bindings(rows.bindings, catalog)
    owners = _owners(rows.owners, catalog)
    plans = _plans(rows.plans, catalog)
    found = [*bindings, *owners, *plans]
    if found:
        return found
    binding_ids = binding_map(rows.bindings)
    owner_ids = owner_map(rows.owners)
    plan_ids = plan_map(rows.plans)
    found.extend(_sync(rows.sync, catalog, binding_ids, owner_ids))
    found.extend(_operations(rows.operations, catalog, binding_ids, plan_ids, owner_ids))
    found.extend(_approvals(rows.approvals, rows.plans, rows.operations, plan_ids))
    found.extend(conflict_problems(rows.conflicts, catalog, binding_ids, plan_ids))
    if found:
        return found
    found.extend(
        receipt_problems(
            rows.receipts,
            catalog,
            binding_ids,
            sync_map(rows.sync),
            plan_ids,
            operation_map(rows.operations),
            approval_map(rows.approvals),
            conflict_map(rows.conflicts),
        )
    )
    return found


def _bindings(rows: tuple[Binding, ...], catalog: InterchangeContract) -> list[ContractError]:
    found: list[ContractError] = []
    seen: set[BindingKey] = set()
    active_objects: set[tuple[str, str, str]] = set()
    active_subjects: set[tuple[str, str, str, str]] = set()
    for index, row in enumerate(rows):
        path: Location = ("bindings", index)
        found.extend(_binding(row, path, catalog))
        identity = (row.counterpart_id, row.resource, row.counterpart_key, row.binding_version)
        if identity in seen:
            found.append(
                problem(path, "duplicate_binding", "keep one row for this binding version")
            )
        seen.add(identity)
        if row.ended_at is None:
            found.extend(_active(row, path, active_objects, active_subjects))
    return found


def _binding(row: Binding, path: Location, catalog: InterchangeContract) -> list[ContractError]:
    found = counterpart(row.counterpart_id, (*path, "counterpart_id"))
    found.extend(mapped_ref(row.resource, row.class_id, catalog, path))
    found.extend(complete(row.counterpart_key, (*path, "counterpart_key")))
    spec = catalog.classes_by_id.get(row.class_id)
    found.extend(binding_series(row, None if spec is None else spec.kind, path))
    found.extend(version(row.binding_version, (*path, "binding_version")))
    found.extend(instant(row.bound_at, (*path, "bound_at")))
    if row.ended_at is not None:
        found.extend(instant(row.ended_at, (*path, "ended_at")))
    found.extend(
        binding_shape(
            row.status, row.redirect_state, row.redirect_kn_id, row.subject, row.ended_at, path
        )
    )
    found.extend(rights(row.rights, (*path, "rights")))
    found.extend(provenance(row.provenance, (*path, "provenance")))
    return found


def _active(
    row: Binding,
    path: Location,
    objects: set[tuple[str, str, str]],
    subjects: set[tuple[str, str, str, str]],
) -> list[ContractError]:
    object_key = (row.counterpart_id, row.resource, row.counterpart_key)
    subject_key = (row.subject, row.counterpart_id, row.resource, row.series)
    if object_key in objects or subject_key in subjects:
        return [problem(path, "duplicate_binding", "keep one active binding")]
    objects.add(object_key)
    subjects.add(subject_key)
    return []


def _owners(rows: tuple[FieldOwner, ...], catalog: InterchangeContract) -> list[ContractError]:
    found: list[ContractError] = []
    seen: set[FieldKey] = set()
    for index, row in enumerate(rows):
        path: Location = ("owners", index)
        identity = (row.counterpart_id, row.resource, row.field_id)
        found.extend(counterpart(row.counterpart_id, (*path, "counterpart_id")))
        found.extend(counterpart_resource(row.resource, (*path, "resource")))
        found.extend(field_ref(row.class_id, row.field_id, catalog, (*path, "field_id")))
        found.extend(owner(row.owner, (*path, "owner")))
        found.extend(rights(row.rights, (*path, "rights")))
        if identity in seen:
            found.append(problem(path, "ownership", "keep one owner for this field"))
        seen.add(identity)
    return found


def _plans(rows: tuple[Plan, ...], catalog: InterchangeContract) -> list[ContractError]:
    found: list[ContractError] = []
    seen: set[PlanKey] = set()
    for index, row in enumerate(rows):
        path: Location = ("plans", index)
        found.extend(counterpart(row.counterpart_id, (*path, "counterpart_id")))
        found.extend(version(row.plan_version, (*path, "plan_version")))
        found.extend(plan_status(row.status, (*path, "status")))
        found.extend(instant(row.created_at, (*path, "created_at")))
        found.extend(contract_ref(row.contract_version, row.contract_digest, catalog, path))
        found.extend(rights(row.rights, (*path, "rights")))
        found.extend(provenance(row.provenance, (*path, "provenance")))
        identity = (row.counterpart_id, row.plan_version)
        if identity in seen:
            found.append(problem(path, "duplicate", "keep one plan version"))
        seen.add(identity)
    return found


def _sync(
    rows: tuple[FieldSync, ...],
    catalog: InterchangeContract,
    bindings: dict[BindingKey, Binding],
    owners: dict[FieldKey, FieldOwner],
) -> list[ContractError]:
    found: list[ContractError] = []
    seen: set[SyncKey] = set()
    for index, row in enumerate(rows):
        path: Location = ("sync", index)
        found.extend(_sync_row(row, path, catalog, bindings, owners))
        identity = sync_key(row)
        if identity in seen:
            found.append(problem(path, "duplicate", "keep one sync row for this field"))
        seen.add(identity)
    return found


def _sync_row(
    row: FieldSync,
    path: Location,
    catalog: InterchangeContract,
    bindings: dict[BindingKey, Binding],
    owners: dict[FieldKey, FieldOwner],
) -> list[ContractError]:
    found = field_ref(row.class_id, row.field_id, catalog, (*path, "field_id"))
    found.extend(bound_class(row.class_id, bindings.get(binding_key(row)), path))
    owned = owners.get((row.counterpart_id, row.resource, row.field_id))
    if owned is None:
        found.append(problem(path, "ownership", "declare the field owner"))
    elif owned.owner != row.owner:
        found.append(problem((*path, "owner"), "ownership", "use the declared field owner"))
    found.extend(owner(row.owner, (*path, "owner")))
    found.extend(sync_state(row.sync_state, (*path, "sync_state")))
    found.extend(hashed(row.base, (*path, "base")))
    found.extend(hashed(row.kn, (*path, "kn")))
    found.extend(hashed(row.counterpart, (*path, "counterpart")))
    return found


def _operations(
    rows: tuple[Operation, ...],
    catalog: InterchangeContract,
    bindings: dict[BindingKey, Binding],
    plans: dict[PlanKey, Plan],
    owners: dict[FieldKey, FieldOwner],
) -> list[ContractError]:
    found: list[ContractError] = []
    seen: set[OperationKey] = set()
    for index, row in enumerate(rows):
        path: Location = ("operations", index)
        found.extend(_operation(row, path, catalog, bindings, plans, owners))
        identity = operation_identity(row)
        if identity in seen:
            found.append(problem(path, "duplicate", "keep one operation for this field"))
        seen.add(identity)
    return found


def _operation(
    row: Operation,
    path: Location,
    catalog: InterchangeContract,
    bindings: dict[BindingKey, Binding],
    plans: dict[PlanKey, Plan],
    owners: dict[FieldKey, FieldOwner],
) -> list[ContractError]:
    found: list[ContractError] = []
    if (row.counterpart_id, row.plan_version) not in plans:
        found.append(problem(path, "reference", "cite a plan in this batch"))
    found.extend(bound_class(row.class_id, bindings.get(binding_key(row)), path))
    found.extend(field_ref(row.class_id, row.field_id, catalog, (*path, "field_id")))
    found.extend(action(row.action, (*path, "action")))
    found.extend(
        declared_owner(row.owner, row.counterpart_id, row.resource, row.field_id, owners, path)
    )
    found.extend(rights(row.rights, (*path, "rights")))
    if row.sequence < 1:
        found.append(problem((*path, "sequence"), "key", "start operation order at one"))
    found.extend(version(row.before_version, (*path, "before_version")))
    found.extend(digest(row.before_hash, (*path, "before_hash")))
    found.extend(version(row.after_version, (*path, "after_version")))
    found.extend(digest(row.after_hash, (*path, "after_hash")))
    return found


def _approvals(
    rows: tuple[Approval, ...],
    plans: tuple[Plan, ...],
    operations: tuple[Operation, ...],
    plan_ids: dict[PlanKey, Plan],
) -> list[ContractError]:
    found: list[ContractError] = []
    seen: set[PlanKey] = set()
    for index, row in enumerate(rows):
        path: Location = ("approvals", index)
        found.extend(_approval(row, path, plan_ids, operations))
        identity = (row.counterpart_id, row.plan_version)
        if identity in seen:
            found.append(problem(path, "duplicate", "keep one approval for this plan"))
        seen.add(identity)
    found.extend(_approval_required(plans, seen))
    return found


def _approval(
    row: Approval,
    path: Location,
    plans: dict[PlanKey, Plan],
    operations: tuple[Operation, ...],
) -> list[ContractError]:
    plan = plans.get((row.counterpart_id, row.plan_version))
    found: list[ContractError] = []
    if plan is None:
        found.append(problem(path, "reference", "cite a plan in this batch"))
    elif row.target_digest != plan_target(plan, operations):
        found.append(problem((*path, "target_digest"), "version", "bind the approval to the plan"))
    elif not _decision_matches(plan.status, row.decision):
        found.append(
            problem((*path, "decision"), "approval", "match the decision to the plan status")
        )
    found.extend(decision(row.decision, (*path, "decision")))
    found.extend(token(row.approver, (*path, "approver"), "use an approver id"))
    found.extend(instant(row.approved_at, (*path, "approved_at")))
    found.extend(
        member(row.purpose, VERIFICATION_PURPOSES, (*path, "purpose"), "use a review purpose")
    )
    found.extend(rights(row.rights, (*path, "rights")))
    found.extend(provenance(row.provenance, (*path, "provenance")))
    return found


def _decision_matches(status: str, choice: str) -> bool:
    if status in {"approved", "applied"}:
        return choice == "approved"
    if status == "refused":
        return choice == "rejected"
    return False


def _approval_required(plans: tuple[Plan, ...], approved: set[PlanKey]) -> list[ContractError]:
    found: list[ContractError] = []
    for index, plan in enumerate(plans):
        needs = plan.status in {"approved", "applied", "refused"}
        identity = (plan.counterpart_id, plan.plan_version)
        if needs and identity not in approved:
            found.append(problem(("plans", index), "approval", "record the plan decision"))
        if not needs and identity in approved:
            found.append(problem(("plans", index), "approval", "leave a draft without a decision"))
    return found
