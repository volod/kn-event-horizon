"""Map one parsed native record to its tracked delivery and identity observation.

A record the rules cannot map exactly returns its problems instead, and the quality stage
quarantines it or stops the batch. Fields the record omits are not stated; a null, blank or
empty value is stated empty and never becomes a zero or a default.
"""

from collections.abc import Mapping
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import ValidationError

from kn.engine.mapping.model import (
    Context,
    InvalidRecord,
    MappedRecord,
    NativeRecord,
    Problem,
    RelationRef,
)
from kn.engine.mapping.rules import FieldRule, MappingRules
from kn.engine.mapping.values import native_text, typed_value
from kn.evidence.records import Time
from kn.identity.matching.observe import Key, Observation, Reading
from kn.identity.model import SourceKey
from kn.identity.tracking import mapping as tracking
from kn.identity.tracking.delivery import Delivery, SetItem, SetStatement, Statement

_CLAIM_TIMES = ("event", "published", "valid_from", "valid_to")


def map_record(
    rules: MappingRules, context: Context, row: NativeRecord
) -> MappedRecord | InvalidRecord:
    problems: list[Problem] = []
    native = row.fields
    try:
        record = tracking.record_key(rules.source, context.source_id, native)
        if "\x00" in record.key:
            raise ValueError("record_key_missing")
    except ValueError:
        problems.append(Problem("record_key_missing", ",".join(rules.source["record_key"])))
        record = None
    entity_class = None
    if rules.classes:
        entity_class = rules.classes.get(row.native_class or "")
        if entity_class is None:
            problems.append(Problem("class_unmapped"))
    times, updated = _times(rules, native, problems)
    statements, sets = _fields(rules, row, times, problems)
    relations = tuple(_relations(rules, context.source_id, row, problems))
    observation_inputs = _identity(rules, native, problems)
    try:
        version = tracking.version(rules.source, native)
    except ValueError:
        problems.append(Problem("value_invalid", rules.source.get("version_field")))
        version = None
    if problems or record is None:
        return InvalidRecord(record, tuple(problems))
    capture = context.capture
    try:
        delivery = Delivery(
            record=record,
            version=version,
            source_updated_at=updated,
            ordering=tracking.ordering(rules.source),
            fetch_id=capture.fetch_id,
            archive_record_id=capture.record_id,
            fetched_at=capture.fetched_at,
            origin_uri=capture.origin_uri,
            locator_kind="json_pointer",
            rights=capture.retention.access,
            code_digest=capture.code_sha256,
            contract_digest=context.contract_digest,
            assertion_type="declared",
            evidence_class="primary",
            citation=context.citation,
            statements=tuple(statements),
            sets=tuple(sets),
        )
    except ValidationError:
        return InvalidRecord(record, (Problem("value_invalid", rules.source.get("version_field")),))
    attributes, keys = observation_inputs
    observation = Observation(
        record=record,
        version=delivery.version_text,
        observed_at=capture.fetched_at,
        attributes=attributes,
        authoritative=keys,
    )
    return MappedRecord(row.locator, entity_class, observation, delivery, relations)


def pointer(base: str, name: str) -> str:
    return f"{base}/{name.replace('~', '~0').replace('/', '~1')}"


def _times(
    rules: MappingRules, native: Mapping[str, Any], problems: list[Problem]
) -> tuple[dict[str, Time], datetime | None]:
    times: dict[str, Time] = {}
    updated: datetime | None = None
    for name, slot, item in rules.times:
        value = native.get(name)
        if tracking.is_empty(value):
            continue
        try:
            stated = tracking.stated_time(item, native_text(value))
        except ValueError:
            problems.append(Problem("time_invalid", name))
            continue
        if slot == tracking.UPDATED:
            updated = stated.at
        elif slot in _CLAIM_TIMES:
            times[slot] = stated
    start, end = times.get("valid_from"), times.get("valid_to")
    if start is not None and end is not None and end.at <= start.at:
        problems.append(Problem("time_invalid"))
        del times["valid_from"], times["valid_to"]
    return times, updated


def _fields(
    rules: MappingRules, row: NativeRecord, times: dict[str, Time], problems: list[Problem]
) -> tuple[list[Statement], list[SetStatement]]:
    statements: list[Statement] = []
    sets: list[SetStatement] = []
    for rule in rules.fields:
        if rule.native not in row.fields:
            continue
        value = row.fields[rule.native]
        locator = pointer(row.locator, rule.native)
        try:
            if rule.many:
                sets.append(_set(rules, rule, row, value, locator, times))
            elif tracking.is_empty(value):
                original = value if isinstance(value, str) else None
                statements.append(
                    Statement(field_id=rule.field_id, original_value=original, locator=locator)
                )
            else:
                reading = _reading(rules, rule, row, value, locator, times)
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
) -> SetStatement:
    if value is None:
        value = []
    if not isinstance(value, list):
        raise ValueError("value_invalid")
    items: dict[str, SetItem] = {}
    for index, member in enumerate(value):
        if tracking.is_empty(member):
            raise ValueError("value_invalid")
        item = SetItem(**_reading(rules, rule, row, member, f"{locator}/{index}", times))
        items.setdefault(item.item_key, item)
    return SetStatement(field_id=rule.field_id, locator=locator, items=tuple(items.values()))


def _reading(
    rules: MappingRules,
    rule: FieldRule,
    row: NativeRecord,
    value: object,
    locator: str,
    times: dict[str, Time],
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
        **times,
    }


def _original(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, str | int | Decimal):
        return str(value)
    raise ValueError("value_invalid")


def _relations(
    rules: MappingRules, source_id: str, row: NativeRecord, problems: list[Problem]
) -> list[RelationRef]:
    result = []
    for native, relation_id in rules.relations:
        if native not in row.fields:
            continue
        value = row.fields[native]
        locator = pointer(row.locator, native)
        members = value if isinstance(value, list) else [] if value is None else [value]
        try:
            targets = tuple(
                (SourceKey(source=source_id, key=native_text(member)), f"{locator}/{index}")
                for index, member in enumerate(members)
                if not tracking.is_empty(member)
            )
        except ValueError:
            problems.append(Problem("value_invalid", native))
            continue
        result.append(RelationRef(relation_id, locator, targets))
    return result


def _identity(
    rules: MappingRules, native: Mapping[str, Any], problems: list[Problem]
) -> tuple[tuple[Reading, ...], tuple[Key, ...]]:
    attributes: list[Reading] = []
    keys: list[Key] = []
    try:
        for rule in rules.attributes:
            if not tracking.is_empty(value := native.get(rule.native)):
                attributes.append(Reading(field_id=rule.field_id, value=native_text(value)))
        for name, namespace, issuer in rules.identifiers:
            if not tracking.is_empty(value := native.get(name)):
                keys.append(Key(namespace=namespace, issuer=issuer, value=native_text(value)))
    except (ValueError, ValidationError):
        problems.append(Problem("value_invalid"))
    return tuple(attributes), tuple(keys)
