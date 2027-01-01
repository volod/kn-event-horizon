"""Group current claims into observation and relation records.

Claims that share a subject, a class and a condition set are one record. A field stated
more than once keeps the later statement, so the snapshot has one current reading. A statement that
empties a field takes no value of another source away. A record
whose latest statements disagree on a field is left out and reported. A condition set whose keys
the interchange conditions cannot carry is written as `series`,
the digest of that set, on every field.

The claims of a relation are also grouped by the target that their source record states, so each
substitute of a part is a record of its own. One source record supplies all its fields.
"""

import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from kn.contracts.model import canonical
from kn.identity.model import SourceKey
from kn.interchange.export.model import (
    ExportLoss,
    ObservationSnapshot,
    Reading,
    RelationSnapshot,
)
from kn.interchange.export.ties import DISPUTED, changed, citation, declaration_rank, latest
from kn.interchange.model import ClassSpec, InterchangeContract
from kn.review.model import digest

SERIES_CONDITION = "series"
TARGET_FIELD = "substitute.target_part"
SUBJECT_REASON = "subject is not a class of this observation"
SPLIT_SUBJECT = "a split gave the record of this observation to no successor"
WITHDRAWN_CONDITIONS = "conditions of an emptied field were withdrawn with its value"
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
    # The source record that states it.
    record: SourceKey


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
    classes: Mapping[str, tuple[str, ...]],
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
        items = _without_lost_members(items)
        if spec.kind == "observation":
            _observation(kn_id, spec, items, classes, observations, omissions)
            continue
        groups, unclear = _by_target(items)
        omissions.extend([ExportLoss(DISPUTED, class_id, kn_id, TARGET_FIELD)] * unclear)
        for group in groups:
            _relation(kn_id, spec, group, classes, relations, omissions)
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
    """Statements by the record they become. Sets with one wire form are one record."""
    found: dict[tuple[str, str, str], list[Statement]] = defaultdict(list)
    for item in statements:
        found[(item.kn_id, item.class_id, canonical(wire_conditions(item.conditions)))].append(item)
    return found


def _without_lost_members(items: Sequence[Statement]) -> list[Statement]:
    """Statements without the emptied members of a set that still has others.

    A record has one current claim of a scalar field, so an emptied claim beside a current value of
    the same record and field is a member that the set lost. The field itself is not empty.
    """
    valued = {(item.record, item.field_id) for item in items if item.reading.has_value}
    return [
        item
        for item in items
        if item.reading.change != "emptied" or (item.record, item.field_id) not in valued
    ]


def _without_ended(items: Sequence[Statement]) -> list[Statement]:
    """Statements without the sources that emptied a field which another source still states.

    A source empties what it stated itself. The reading of another source under the same conditions
    stands, although it is older.
    """
    stated: dict[tuple[str, str], list[Statement]] = defaultdict(list)
    for item in items:
        stated[item.field_id, item.record.source].append(item)
    newest = {key: latest(held, lambda item: item.reading) for key, held in stated.items()}
    ended = {key for key, item in newest.items() if item and item.reading.change == "emptied"}
    valued = {item.field_id for key, item in newest.items() if item and item.reading.has_value}
    return [
        item
        for item in items
        if (item.field_id, item.record.source) not in ended or item.field_id not in valued
    ]


def _by_target(items: Sequence[Statement]) -> tuple[list[list[Statement]], int]:
    """The statements of each relation, and how many source records state several targets.

    Records that state one target are one relation. A record without a target stays alone, so its
    other fields enter no other relation. A new scalar value supersedes the earlier one, so several
    current targets are members of one set that the record states together, whatever their times.
    Each group keeps the given order.
    """
    targets: dict[SourceKey, set[str]] = defaultdict(set)
    for item in items:
        if (target := _stated_target(item)) is not None:
            targets[item.record].add(target)
    groups: dict[str | SourceKey, list[Statement]] = defaultdict(list)
    for item in items:
        stated = targets.get(item.record, set())
        if len(stated) > 1:
            continue
        groups[next(iter(stated), item.record)].append(item)
    return list(groups.values()), sum(len(stated) > 1 for stated in targets.values())


def _current(
    kn_id: str, class_id: str, items: Sequence[Statement], omissions: list[ExportLoss]
) -> tuple[Statement, ...]:
    """The current statement of each field, or none when the latest of a field disagree."""
    stated: dict[str, list[Statement]] = defaultdict(list)
    for item in items:
        stated[item.field_id].append(item)
    chosen = {key: latest(stated[key], lambda item: item.reading) for key in sorted(stated)}
    disputed = [key for key, item in chosen.items() if item is None]
    omissions.extend(ExportLoss(DISPUTED, class_id, kn_id, key) for key in disputed)
    return () if disputed else tuple(item for item in chosen.values() if item is not None)


def _observation(
    kn_id: str,
    spec: ClassSpec,
    stated: Sequence[Statement],
    classes: Mapping[str, tuple[str, ...]],
    observations: list[ObservationSnapshot],
    omissions: list[ExportLoss],
) -> None:
    items = _current(kn_id, spec.id, _without_ended(stated), omissions)
    if not items:
        return
    # Of several classes that can be the subject, the first one names it.
    subject = next((item for item in classes.get(kn_id, ()) if item in spec.subject_classes), None)
    if subject is None:
        omissions.append(ExportLoss(SUBJECT_REASON, spec.id, kn_id))
        return
    observations.append(ObservationSnapshot(spec.id, kn_id, subject, _wired(items)))


def _relation(
    kn_id: str,
    spec: ClassSpec,
    stated: Sequence[Statement],
    classes: Mapping[str, tuple[str, ...]],
    relations: list[RelationSnapshot],
    omissions: list[ExportLoss],
) -> None:
    items = _relation_record(kn_id, spec.id, stated, omissions)
    if not items:
        return
    source_class, target_class = spec.source_class, spec.target_class
    assert source_class is not None and target_class is not None
    target = _target(items)
    if (
        target is None
        or target == kn_id
        or source_class not in classes.get(kn_id, ())
        or target_class not in classes.get(target, ())
    ):
        omissions.append(ExportLoss(TARGET_REASON, spec.id, kn_id))
        return
    relations.append(
        RelationSnapshot(spec.id, kn_id, source_class, target, target_class, _wired(items))
    )


def _relation_record(
    kn_id: str, class_id: str, stated: Sequence[Statement], omissions: list[ExportLoss]
) -> tuple[Statement, ...]:
    """Use the record with the latest revision, including its own unchanged fields.

    Check ties for disputed fields before choosing a record by citation and journal order.
    Never fill gaps from a competing declaration of the same substitute.
    """
    newest = max(changed(item.reading) for item in stated)
    revised = [item for item in stated if changed(item.reading) == newest]
    records = {item.record for item in revised}
    candidates = [item for item in stated if item.record in records]
    if len(records) == 1:
        return _current(kn_id, class_id, candidates, omissions)
    if not _current(kn_id, class_id, candidates, omissions):
        return ()
    chosen = _preferred_record(candidates, revised)
    return _current(kn_id, class_id, chosen, omissions)


def _preferred_record(
    candidates: Sequence[Statement], revised: Sequence[Statement]
) -> list[Statement]:
    """Break a tie between records revised at the same time without comparing their keys."""
    by_record: dict[SourceKey, list[Statement]] = defaultdict(list)
    for item in candidates:
        by_record[item.record].append(item)
    ranks = {
        record: declaration_rank(item.reading for item in items)
        for record, items in by_record.items()
    }
    best = max(ranks.values())
    tied = (item for item in revised if ranks[item.record] == best)
    chosen = min(tied, key=lambda item: citation(item.reading)).record
    return by_record[chosen]


def _target(items: Sequence[Statement]) -> str | None:
    return next((found for item in items if (found := _stated_target(item)) is not None), None)


def _stated_target(item: Statement) -> str | None:
    if item.field_id != TARGET_FIELD or not item.reading.has_value:
        return None
    return item.reading.value if isinstance(item.reading.value, str) else None


def _wired(items: Sequence[Statement]) -> tuple[Reading, ...]:
    wire = wire_conditions(items[0].conditions)
    return tuple(replace(item.reading, conditions=wire) for item in items)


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
