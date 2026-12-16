"""Compare two counterpart schema snapshots on the fields an adapter profile maps."""

from kn.interchange.evolution.facts_model import (
    AdapterProfile,
    ApiField,
    ApiOperation,
    MappedOperation,
    SchemaSnapshot,
)
from kn.interchange.evolution.model import CLASS_OF, EXTERNAL_RANK, Change, ExternalReport

__all__ = ["diff_schemas"]


def diff_schemas(
    before: SchemaSnapshot, after: SchemaSnapshot, profile: AdapterProfile
) -> ExternalReport:
    """Compare mapped operations only. The strictest change sets the schema class."""
    changes: list[Change] = []
    for mapped in profile.operations:
        changes.extend(_operation(before, after, mapped))
    ordered = tuple(sorted(changes, key=lambda item: item.key))
    return ExternalReport(_overall(ordered), before.api_version, after.api_version, ordered)


def _operation(
    before: SchemaSnapshot, after: SchemaSnapshot, mapped: MappedOperation
) -> list[Change]:
    key = f"{mapped.resource}.{mapped.operation}"
    left = _find(before, mapped.resource, mapped.operation)
    right = _find(after, mapped.resource, mapped.operation)
    if left is None or right is None:
        return [Change(key, "endpoint_moved", CLASS_OF["endpoint_moved"])]
    found = _endpoint(key, left, right)
    found.extend(_fields(key, left, right, mapped, before, after))
    found.extend(_filters(key, left, right, mapped))
    return found


def _endpoint(key: str, left: ApiOperation, right: ApiOperation) -> list[Change]:
    found = []
    if left.path != right.path:
        found.append(_change(key, "endpoint_moved"))
    if left.method != right.method:
        found.append(_change(key, "method_changed"))
    if left.pagination != right.pagination:
        found.append(_change(f"{key}.pagination", "pagination"))
    if left.authentication != right.authentication:
        found.append(_change(f"{key}.authentication", "authentication"))
    return found


def _fields(
    key: str,
    left: ApiOperation,
    right: ApiOperation,
    mapped: MappedOperation,
    before: SchemaSnapshot,
    after: SchemaSnapshot,
) -> list[Change]:
    names = set(mapped.fields)
    found = []
    before_ids = {field.id for field in left.fields}
    for field in left.fields:
        if field.name not in names and field.id not in names:
            continue
        later = _by_id(right.fields, field.id)
        field_key = f"{key}.{field.id}"
        if later is None:
            change = "field_moved" if _locate(after, field.id) is not None else "field_removed"
            found.append(_change(field_key, change))
        else:
            found.extend(_field_delta(field_key, field, later))
    found.extend(_new_fields(key, right, names, before_ids, before))
    return found


def _field_delta(key: str, before: ApiField, after: ApiField) -> list[Change]:
    found: list[Change] = []
    if before.name != after.name:
        found.append(_change(key, "field_renamed"))
    if before.type != after.type or before.format != after.format:
        found.append(_change(key, "field_retyped"))
    if not before.read_only and after.read_only:
        found.append(_change(key, "field_read_only"))
    if before.nullable != after.nullable:
        found.append(_change(key, "nullable"))
    if not before.required_on_create and after.required_on_create:
        found.append(_change(key, "required_on_create"))
    if set(before.enum) - set(after.enum):
        found.append(_change(key, "enum_narrowed"))
    elif set(after.enum) - set(before.enum):
        found.append(_change(key, "enum_value"))
    if before.documentation != after.documentation and not found:
        found.append(_change(key, "documentation"))
    return found


def _new_fields(
    key: str,
    right: ApiOperation,
    names: set[str],
    before_ids: set[str],
    before: SchemaSnapshot,
) -> list[Change]:
    found = []
    known = _all_ids(before)
    for field in right.fields:
        if field.id in before_ids or field.id in known:
            continue
        if field.required_on_create or field.required:
            found.append(_change(f"{key}.{field.id}", "required_on_create"))
        elif field.name in names or field.id in names:
            found.append(_change(f"{key}.{field.id}", "new_optional_field"))
    return found


def _filters(
    key: str, left: ApiOperation, right: ApiOperation, mapped: MappedOperation
) -> list[Change]:
    names = set(mapped.filters)
    after = {item.id: item for item in right.filters}
    found = []
    for item in left.filters:
        if item.name not in names and item.id not in names:
            continue
        later = after.get(item.id)
        filter_key = f"{key}.filter.{item.id}"
        if later is None:
            found.append(_change(filter_key, "filter_removed"))
        elif later.name != item.name:
            found.append(_change(filter_key, "filter_renamed"))
    return found


def _locate(snapshot: SchemaSnapshot, field_id: str) -> tuple[ApiOperation, str] | None:
    for resource in snapshot.resources:
        for operation in resource.operations:
            for field in operation.fields:
                if field.id == field_id:
                    return operation, field.id
    return None


def _find(snapshot: SchemaSnapshot, resource: str, operation: str) -> ApiOperation | None:
    for item in snapshot.resources:
        if item.resource != resource:
            continue
        for candidate in item.operations:
            if candidate.operation == operation:
                return candidate
    return None


def _by_id(fields: tuple[ApiField, ...], field_id: str) -> ApiField | None:
    for field in fields:
        if field.id == field_id:
            return field
    return None


def _all_ids(snapshot: SchemaSnapshot) -> set[str]:
    return {
        field.id
        for resource in snapshot.resources
        for operation in resource.operations
        for field in operation.fields
    }


def _change(key: str, name: str) -> Change:
    return Change(key, name, CLASS_OF[name])


def _overall(changes: tuple[Change, ...]) -> str:
    if not changes:
        return "compatible"
    return max(changes, key=lambda item: EXTERNAL_RANK[item.classification]).classification
