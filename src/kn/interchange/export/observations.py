"""Group current claims into observation and relation records.

Claims that share a subject, a class and a condition set are one record. A field stated
more than once keeps the later statement, so the snapshot has one current reading. A record
whose latest statements disagree on a field is left out and reported. A condition set whose keys
the interchange conditions cannot carry is written as `series`,
the digest of that set, on every field. Import stores it, and the next export groups the
same way.
"""

import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from kn.contracts.model import canonical
from kn.interchange.export.model import (
    ExportLoss,
    ObservationSnapshot,
    Reading,
    RelationSnapshot,
)
from kn.interchange.export.ties import DISPUTED, changed, latest
from kn.interchange.model import ClassSpec, InterchangeContract
from kn.review.model import digest

SERIES_CONDITION = "series"
TARGET_FIELD = "substitute.target_part"
SUBJECT_REASON = "subject is not a class of this observation"
TARGET_REASON = "relation target is not an object in this snapshot"
_CONDITION = re.compile(r"^[a-z][a-z0-9_]*$")


@dataclass(frozen=True, slots=True)
class Statement:
    """One current claim, before condition sets are merged into records."""

    kn_id: str
    class_id: str
    field_id: str
    conditions: dict[str, Any]
    reading: Reading


def linked_fields(contract: InterchangeContract) -> dict[str, str]:
    """Field IDs that belong to exactly one observation or relation class."""
    found: dict[str, str] = {}
    for spec in contract.fields:
        owners = [
            class_id
            for class_id in spec.classes
            if contract.classes_by_id[class_id].kind != "object"
        ]
        if len(owners) == 1:
            found[spec.field_id] = owners[0]
    return found


def collect_observations(
    statements: Sequence[Statement],
    classes: Mapping[str, str],
    contract: InterchangeContract,
) -> tuple[tuple[ObservationSnapshot, ...], tuple[RelationSnapshot, ...], tuple[ExportLoss, ...]]:
    """The records and the omissions one set of statements, in journal order, produces."""
    observations: list[ObservationSnapshot] = []
    relations: list[RelationSnapshot] = []
    omissions: list[ExportLoss] = []
    for (kn_id, class_id, _conditions), items in _grouped(statements).items():
        spec = contract.classes_by_id.get(class_id)
        if spec is None:
            continue
        current, disputed = _current(items)
        if disputed:
            omissions.extend(ExportLoss(DISPUTED, class_id, kn_id, item) for item in disputed)
            continue
        if spec.kind == "observation":
            _observation(kn_id, spec, current, classes, observations, omissions)
        else:
            _relation(kn_id, spec, current, classes, relations, omissions)
    return (
        tuple(sorted(observations, key=_observation_order)),
        tuple(sorted(relations, key=_relation_order)),
        tuple(sorted(omissions, key=_omission_order)),
    )


def wire_conditions(conditions: Mapping[str, Any]) -> dict[str, Any] | None:
    """Conditions the wire can carry. An unusable set becomes one series digest."""
    if not conditions:
        return None
    if all(_key(key) and _scalar(value) for key, value in conditions.items()):
        return dict(conditions)
    return {SERIES_CONDITION: digest(dict(conditions))}


def _grouped(statements: Sequence[Statement]) -> dict[tuple[str, str, str], list[Statement]]:
    """Statements by the record they become. An imported set has only its wire form."""
    found: dict[tuple[str, str, str], list[Statement]] = defaultdict(list)
    for item in statements:
        found[(item.kn_id, item.class_id, canonical(wire_conditions(item.conditions)))].append(item)
    return found


def _current(items: Sequence[Statement]) -> tuple[tuple[Statement, ...], tuple[str, ...]]:
    """The current statement of each field, and the fields whose latest statements disagree."""
    stated: dict[str, list[Statement]] = defaultdict(list)
    for item in items:
        stated[item.field_id].append(item)
    chosen = {key: latest(stated[key], lambda item: item.reading) for key in sorted(stated)}
    current = tuple(item for item in chosen.values() if item is not None)
    return current, tuple(key for key, item in chosen.items() if item is None)


def _observation(
    kn_id: str,
    spec: ClassSpec,
    items: Sequence[Statement],
    classes: Mapping[str, str],
    observations: list[ObservationSnapshot],
    omissions: list[ExportLoss],
) -> None:
    subject = classes.get(kn_id)
    if not isinstance(subject, str) or subject not in spec.subject_classes:
        omissions.append(ExportLoss(SUBJECT_REASON, spec.id, kn_id))
        return
    readings = _wired(items)
    observations.append(ObservationSnapshot(spec.id, kn_id, subject, readings, _revised(readings)))


def _relation(
    kn_id: str,
    spec: ClassSpec,
    items: Sequence[Statement],
    classes: Mapping[str, str],
    relations: list[RelationSnapshot],
    omissions: list[ExportLoss],
) -> None:
    source = classes.get(kn_id)
    target = _target(items)
    target_class = None if target is None else classes.get(target)
    distinct = target is not None and target != kn_id
    if source != spec.source_class or target_class != spec.target_class or not distinct:
        omissions.append(ExportLoss(TARGET_REASON, spec.id, kn_id))
        return
    assert source is not None and target is not None and target_class is not None
    readings = _wired(items)
    relations.append(
        RelationSnapshot(spec.id, kn_id, source, target, target_class, readings, _revised(readings))
    )


def _target(items: Sequence[Statement]) -> str | None:
    for item in items:
        if item.field_id != TARGET_FIELD or not item.reading.has_value:
            continue
        if isinstance(item.reading.value, str):
            return item.reading.value
    return None


def _wired(items: Sequence[Statement]) -> tuple[Reading, ...]:
    wire = wire_conditions(items[0].conditions)
    return tuple(replace(item.reading, conditions=wire) for item in items)


def _revised(readings: Sequence[Reading]) -> str | None:
    return max(readings, key=changed).changed_at if readings else None


def _key(key: object) -> bool:
    return isinstance(key, str) and _CONDITION.fullmatch(key) is not None


def _scalar(value: object) -> bool:
    if isinstance(value, str):
        return "\x00" not in value
    if type(value) is float:
        return value == value and value not in {float("inf"), float("-inf")}
    return type(value) is int or type(value) is bool or value is None


def _observation_order(item: ObservationSnapshot) -> tuple[str, str, str]:
    marker = "" if not item.readings else canonical(item.readings[0].conditions or {})
    return (item.class_id, item.subject_kn_id, marker)


def _relation_order(item: RelationSnapshot) -> tuple[str, str, str]:
    return (item.class_id, item.source_kn_id, item.target_kn_id)


def _omission_order(item: ExportLoss) -> tuple[str, str, str, str]:
    return (item.reason, item.class_id or "", item.kn_id or "", item.field_id or "")
