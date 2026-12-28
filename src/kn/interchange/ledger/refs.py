"""Lookups shared by ledger checks. A missing row is a reference error, not a guess."""

from collections.abc import Iterable

from kn.contracts.diagnostics import ContractError, Location
from kn.interchange.ledger.checks import counterpart_resource, owner, problem
from kn.interchange.ledger.model import (
    Approval,
    Binding,
    Conflict,
    FieldOwner,
    FieldSync,
    Operation,
    Plan,
    Receipt,
    ValueHash,
)
from kn.interchange.model import InterchangeContract

BindingKey = tuple[str, str, str, str]
FieldKey = tuple[str, str, str]
PlanKey = tuple[str, str]
SyncKey = tuple[str, str, str, str, str]
OperationKey = tuple[str, str, str, str, str, str]
ConflictKey = tuple[str, str, str, str, str, str]


def class_ref(class_id: str, catalog: InterchangeContract, path: Location) -> list[ContractError]:
    if class_id not in catalog.classes_by_id:
        return [problem(path, "reference", "name an interchange class")]
    return []


def mapped_ref(
    resource: str, class_id: str, catalog: InterchangeContract, path: Location
) -> list[ContractError]:
    """A row names the counterpart resource and the interchange class it maps to."""
    found = counterpart_resource(resource, (*path, "resource"))
    found.extend(class_ref(class_id, catalog, (*path, "class_id")))
    return found


def bound_class(class_id: str, binding: Binding | None, path: Location) -> list[ContractError]:
    """A row cites a binding in the batch and has its interchange class."""
    if binding is None:
        return [problem(path, "reference", "cite a binding in this batch")]
    if binding.class_id != class_id:
        return [problem((*path, "class_id"), "reference", "use the binding class")]
    return []


def field_ref(
    class_id: str, field_id: str, catalog: InterchangeContract, path: Location
) -> list[ContractError]:
    found = class_ref(class_id, catalog, path)
    spec = catalog.fields_by_id.get(field_id)
    if spec is None or class_id not in spec.classes:
        found.append(problem(path, "reference", "name a field of this class"))
    return found


def contract_ref(
    contract_version: str, contract_digest: str, catalog: InterchangeContract, path: Location
) -> list[ContractError]:
    if contract_version != catalog.version or contract_digest != catalog.digest:
        return [problem(path, "version", "use the loaded interchange contract")]
    return []


def binding_key(row: Binding | FieldSync | Operation | Receipt) -> BindingKey:
    return (row.counterpart_id, row.resource, row.counterpart_key, row.binding_version)


def next_version(rows: Iterable[Binding], resource: str, key: str) -> str:
    """The version of the next binding of one counterpart object."""
    earlier = sum((row.resource, row.counterpart_key) == (resource, key) for row in rows)
    return str(earlier + 1)


def sync_key(row: FieldSync) -> SyncKey:
    return (*binding_key(row), row.field_id)


def operation_identity(row: Operation | Receipt) -> OperationKey:
    return (
        row.counterpart_id,
        row.plan_version,
        row.resource,
        row.counterpart_key,
        row.binding_version,
        row.field_id,
    )


def declared_owner(
    value: str,
    counterpart_id: str,
    resource: str,
    field_id: str,
    owners: dict[FieldKey, FieldOwner],
    path: Location,
) -> list[ContractError]:
    found = owner(value, (*path, "owner"))
    declared = owners.get((counterpart_id, resource, field_id))
    if declared is None:
        found.append(problem(path, "ownership", "declare the field owner"))
    elif declared.owner != value:
        found.append(problem((*path, "owner"), "ownership", "use the declared field owner"))
    return found


def binding_map(rows: tuple[Binding, ...]) -> dict[BindingKey, Binding]:
    return {binding_key(row): row for row in rows}


def owner_map(rows: tuple[FieldOwner, ...]) -> dict[FieldKey, FieldOwner]:
    return {(row.counterpart_id, row.resource, row.field_id): row for row in rows}


def plan_map(rows: tuple[Plan, ...]) -> dict[PlanKey, Plan]:
    return {(row.counterpart_id, row.plan_version): row for row in rows}


def sync_map(rows: tuple[FieldSync, ...]) -> dict[SyncKey, FieldSync]:
    return {sync_key(row): row for row in rows}


def operation_map(rows: tuple[Operation, ...]) -> dict[OperationKey, Operation]:
    return {operation_identity(row): row for row in rows}


def approval_map(rows: tuple[Approval, ...]) -> dict[PlanKey, Approval]:
    return {(row.counterpart_id, row.plan_version): row for row in rows}


def conflict_map(rows: tuple[Conflict, ...]) -> dict[ConflictKey, Conflict]:
    return {_conflict_key(row): row for row in rows}


def _conflict_key(row: Conflict) -> ConflictKey:
    return (
        row.kind,
        row.counterpart_id,
        row.resource,
        row.counterpart_key,
        row.field_id,
        row.opened_at.isoformat(),
    )


def conflict_identity(
    kind: str,
    counterpart_id: str,
    resource: str,
    counterpart_key: str,
    field_id: str,
    opened_at: str,
) -> ConflictKey:
    return (kind, counterpart_id, resource, counterpart_key, field_id, opened_at)


def same_version(
    left: ValueHash, right: ValueHash, path: Location, name: str
) -> list[ContractError]:
    if (left.version, left.digest, left.value) != (right.version, right.digest, right.value):
        return [problem(path, "version", f"keep the stored {name} comparison version")]
    return []
