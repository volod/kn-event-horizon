"""Map one parsed native record to its tracked delivery and identity observation.

A record the rules cannot map exactly returns its problems instead, and the quality stage
quarantines it or stops the batch. Fields the record omits are not stated; a null, blank or
empty value is stated empty and never becomes a zero or a default.
"""

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from pydantic import ValidationError

from kn.engine.mapping.fields import mapped_fields, pointer, stated_revision
from kn.engine.mapping.model import (
    Context,
    InvalidRecord,
    MappedRecord,
    NativeRecord,
    Problem,
    RelationRef,
)
from kn.engine.mapping.rules import MappingRules
from kn.engine.mapping.values import native_text
from kn.evidence.records import Time
from kn.identity.matching.observe import Key, Observation, Reading
from kn.identity.model import SourceKey
from kn.identity.tracking import mapping as tracking
from kn.identity.tracking.delivery import Delivery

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
    except ValidationError:
        problems.append(Problem("value_invalid", ",".join(rules.source["record_key"])))
        record = None
    except ValueError:
        problems.append(Problem("record_key_missing", ",".join(rules.source["record_key"])))
        record = None
    entity_class = None
    if rules.classes:
        entity_class = rules.classes.get(row.native_class or "")
        if entity_class is None:
            problems.append(Problem("class_unmapped"))
    times, updated = _times(rules, native, problems)
    statements, sets = mapped_fields(rules, row, times, problems)
    relations = tuple(_relations(rules, context.source_id, row, times, problems))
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
    try:
        observation = Observation(
            record=record,
            version=delivery.version_text,
            observed_at=capture.fetched_at,
            attributes=attributes,
            authoritative=keys,
        )
    except ValidationError:
        return InvalidRecord(record, (Problem("value_invalid"),))
    return MappedRecord(row.locator, entity_class, observation, delivery, relations)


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


def _relations(
    rules: MappingRules,
    source_id: str,
    row: NativeRecord,
    times: Mapping[str, Time],
    problems: list[Problem],
) -> list[RelationRef]:
    result = []
    stated = {**times, "revision_kind": stated_revision(row)}
    for rule in rules.relations:
        native = rule.native
        if native not in row.fields:
            continue
        locator = pointer(row.locator, native)
        try:
            targets = _targets(source_id, row.fields[native], locator)
            if not rule.many and len({target.key for target, _ in targets}) > 1:
                raise ValueError("a field with one value has one target")
        except ValueError:
            problems.append(Problem("value_invalid", native))
            continue
        result.append(
            RelationRef(rule.field_id, locator, targets, rule.many, stated, rule.observed)
        )
    return result


def _targets(source_id: str, value: object, locator: str) -> tuple[tuple[SourceKey, str], ...]:
    members = value if isinstance(value, list) else [] if value is None else [value]
    return tuple(
        (SourceKey(source=source_id, key=native_text(member)), f"{locator}/{index}")
        for index, member in enumerate(members)
        if not tracking.is_empty(member)
    )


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
