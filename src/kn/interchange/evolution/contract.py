"""Classify a contract diff by field ID and class ID."""

from kn.interchange.evolution.bump import actual_bump, bump_ok, required_bump
from kn.interchange.evolution.model import (
    CLASS_OF,
    CONTRACT_RANK,
    Change,
    ClassView,
    ContractReport,
    ContractView,
    FieldView,
    parse_version,
)


def classify(before: ContractView, after: ContractView) -> ContractReport:
    """Compare two snapshots. The strictest change sets the contract class."""
    changes = tuple(sorted(_changes(before, after), key=lambda item: item.key))
    classification = _overall(changes)
    required = required_bump(classification, parse_version(before.version), changed=bool(changes))
    actual = actual_bump(parse_version(before.version), parse_version(after.version))
    return ContractReport(
        classification,
        required,
        actual,
        bump_ok(required, actual),
        before.version,
        after.version,
        changes,
    )


def _changes(before: ContractView, after: ContractView) -> list[Change]:
    found = [
        _change(key, _field_name(before.fields.get(key), after.fields.get(key)))
        for key in set(before.fields) | set(after.fields)
    ]
    found.extend(
        _change(f"class:{key}", _class_name(before.classes.get(key), after.classes.get(key)))
        for key in set(before.classes) | set(after.classes)
    )
    return [item for item in found if item is not None]


def _change(key: str, name: str | None) -> Change | None:
    if name is None:
        return None
    return Change(key, name, CLASS_OF[name])


def _field_name(left: FieldView | None, right: FieldView | None) -> str | None:
    if left is None and right is not None:
        return "optional_to_required" if right.required else "new_optional_field"
    if left is not None and right is None:
        return "removal"
    if left is None or right is None:
        return None
    return field_change(left, right)


def _class_name(left: ClassView | None, right: ClassView | None) -> str | None:
    if left is None and right is not None:
        return "optional_to_required" if right.required else "new_optional_class"
    if left is not None and right is None:
        return "removal"
    if left is None or right is None:
        return None
    return class_change(left, right)


def _overall(changes: tuple[Change, ...]) -> str:
    if not changes:
        return "compatible"
    return max(changes, key=lambda item: CONTRACT_RANK[item.classification]).classification


def field_change(before: FieldView, after: FieldView) -> str | None:
    """The first matching field difference, from breaking through compatible."""
    for check in _FIELD_CHECKS:
        found = check(before, after)
        if found:
            return found
    return None


def class_change(before: ClassView, after: ClassView) -> str | None:
    if before.kind != after.kind:
        return "type_change"
    if before.required != after.required:
        return "optional_to_required" if after.required else "meaning_change"
    if before.signature != after.signature:
        return "meaning_change"
    if before.documentation != after.documentation:
        return "documentation"
    if before.model_dump() != after.model_dump():
        return "meaning_change"
    return None


def _type(before: FieldView, after: FieldView) -> str | None:
    changed = before.value_kind != after.value_kind or before.logical_type != after.logical_type
    if changed or before.partial_date != after.partial_date:
        return "type_change"
    return None


def _unit(before: FieldView, after: FieldView) -> str | None:
    if before.unit != after.unit:
        return "unit_change"
    return None


def _meaning(before: FieldView, after: FieldView) -> str | None:
    if before.meaning != after.meaning or set(before.classes) != set(after.classes):
        return "meaning_change"
    return None


def _required(before: FieldView, after: FieldView) -> str | None:
    if before.required == after.required:
        return None
    if after.required:
        return "optional_to_required"
    return "meaning_change"


def _enum(before: FieldView, after: FieldView) -> str | None:
    if before.enum_open == after.enum_open and set(before.enum) == set(after.enum):
        return None
    removed = set(before.enum) - set(after.enum)
    added = set(after.enum) - set(before.enum)
    if removed and not after.enum_open:
        return "closed_enum_narrowed"
    if removed or not after.enum_open or before.enum_open != after.enum_open:
        return "meaning_change"
    if added:
        return "open_enum_value"
    return "meaning_change"


def _rename(before: FieldView, after: FieldView) -> str | None:
    old_aliases, new_aliases = set(before.aliases), set(after.aliases)
    storage_changed = before.storage_field_id != after.storage_field_id
    if not storage_changed and old_aliases == new_aliases:
        return None
    kept = before.storage_field_id is not None and before.storage_field_id in new_aliases
    if kept or (not storage_changed and old_aliases < new_aliases):
        return "rename"
    return "meaning_change"


def _deprecation(before: FieldView, after: FieldView) -> str | None:
    if before.compatibility == after.compatibility:
        return None
    if after.compatibility == "deprecated":
        return "deprecation"
    return "meaning_change"


def _constraint(before: FieldView, after: FieldView) -> str | None:
    if before.constraint == after.constraint and before.accepts == after.accepts:
        return None
    if before.constraint != after.constraint and before.accepts == after.accepts:
        return "constraint_clarification"
    return "meaning_change"


def _documentation(before: FieldView, after: FieldView) -> str | None:
    if before.documentation != after.documentation:
        return "documentation"
    return None


def _residual(before: FieldView, after: FieldView) -> str | None:
    if _normalized(before) != _normalized(after):
        return "meaning_change"
    return None


def _normalized(view: FieldView) -> dict[str, object]:
    data = view.model_dump()
    for key in ("aliases", "classes", "enum"):
        data[key] = sorted(data[key])
    return data


_FIELD_CHECKS = (
    _type,
    _unit,
    _meaning,
    _required,
    _enum,
    _rename,
    _deprecation,
    _constraint,
    _documentation,
    _residual,
)
