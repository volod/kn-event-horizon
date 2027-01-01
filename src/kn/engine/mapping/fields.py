"""Map native field values to tracked statements, including revision kind."""

from decimal import Decimal
from typing import Any, cast

from kn.engine.mapping.model import NativeRecord, Problem
from kn.engine.mapping.rules import FieldRule, MappingRules
from kn.engine.mapping.values import typed_value
from kn.evidence.records import Time
from kn.evidence.vocabulary import RevisionKind
from kn.identity.tracking import mapping as tracking
from kn.identity.tracking.delivery import SetItem, SetStatement, Statement


def pointer(base: str, name: str) -> str:
    return f"{base}/{name.replace('~', '~0').replace('/', '~1')}"


def mapped_fields(
    rules: MappingRules, row: NativeRecord, times: dict[str, Time], problems: list[Problem]
) -> tuple[list[Statement], list[SetStatement]]:
    statements: list[Statement] = []
    sets: list[SetStatement] = []
    try:
        row_revision = _row_revision(row)
    except ValueError:
        problems.append(Problem("value_invalid", "revision_kind"))
        row_revision = None
    for rule in rules.fields:
        if rule.native not in row.fields:
            continue
        value = row.fields[rule.native]
        locator = pointer(row.locator, rule.native)
        revision = row_revision if row_revision is not None else rule.revision_kind
        try:
            if rule.many:
                sets.append(_set(rules, rule, row, value, locator, times, revision))
            elif tracking.is_empty(value):
                original = value if isinstance(value, str) else None
                statements.append(
                    Statement(
                        field_id=rule.field_id,
                        original_value=original,
                        locator=locator,
                        revision_kind=revision,
                    )
                )
            else:
                reading = _reading(rules, rule, row, value, locator, times, revision)
                statements.append(Statement(field_id=rule.field_id, **reading))
        except (ValueError, ArithmeticError):
            problems.append(Problem("value_invalid", rule.native))
    return statements, sets


def _set(
    rules: MappingRules,
    rule: FieldRule,
    row: NativeRecord,
    value: object,
    locator: str,
    times: dict[str, Time],
    revision: RevisionKind | None,
) -> SetStatement:
    if value is None:
        value = []
    if not isinstance(value, list):
        raise ValueError("value_invalid")
    items: dict[str, SetItem] = {}
    for index, member in enumerate(value):
        if tracking.is_empty(member):
            raise ValueError("value_invalid")
        item = SetItem(**_reading(rules, rule, row, member, f"{locator}/{index}", times, revision))
        items.setdefault(item.item_key, item)
    return SetStatement(field_id=rule.field_id, locator=locator, items=tuple(items.values()))


def _reading(
    rules: MappingRules,
    rule: FieldRule,
    row: NativeRecord,
    value: object,
    locator: str,
    times: dict[str, Time],
    revision: RevisionKind | None,
) -> dict[str, Any]:
    typed = typed_value(
        rule.kind,
        value,
        language=row.language,
        unit=rule.unit,
        codes=rules.codes.get(rule.native),
    )
    return {
        "value": typed,
        "original_value": _original(value),
        "original_unit": rule.unit.symbol if rule.unit is not None else None,
        "locator": locator,
        "revision_kind": revision,
        **times,
    }


def stated_revision(row: NativeRecord) -> RevisionKind | None:
    """The revision kind that the record states for all its fields, when it is a valid one."""
    try:
        return _row_revision(row)
    except ValueError:
        return None


def _row_revision(row: NativeRecord) -> RevisionKind | None:
    """A curated or native row states revision_kind for every mapped field."""
    native = row.fields.get("revision_kind")
    if tracking.is_empty(native):
        return None
    if native == "correction" or native == "scheduled":
        return cast(RevisionKind, native)
    raise ValueError("value_invalid")


def _original(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, str | int | Decimal):
        return str(value)
    raise ValueError("value_invalid")
