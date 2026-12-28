"""The entity classes of the exported objects, and which class takes each field and attribute.

An object has one record for each of its classes, all with one KN ID. A field and an identity
attribute belong to one class, so each stands in the record of that class.
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from kn.evidence.lineage import instant
from kn.interchange.export.model import Reading
from kn.interchange.model import InterchangeContract

# A merge or a split closes the classes of its object, which still states what it was.
_FINAL = frozenset({"merged", "split"})
type _Interval = tuple[datetime, datetime | None]


@dataclass(frozen=True, slots=True)
class ObjectClasses:
    """The classes that an object has, or had when it was merged or split, and their validity."""

    current: tuple[str, ...]
    stated: tuple[dict[str, Any], ...]


def object_classes(
    rows: Sequence[Mapping[str, Any]], kinds: Mapping[str, str]
) -> dict[str, ObjectClasses]:
    """The classes by KN ID. `kinds` names the kind of each lifecycle event."""
    current: dict[str, set[str]] = defaultdict(set)
    intervals: dict[str, dict[str, list[_Interval]]] = defaultdict(lambda: defaultdict(list))
    for row in rows:
        kn_id, entity_class = str(row["kn_id"]), str(row["entity_class"])
        ended = row["ended_event"]
        if ended is None or kinds[str(ended)] in _FINAL:
            current[kn_id].add(entity_class)
        intervals[kn_id][entity_class].append((row["valid_from"], row["valid_to"]))
    return {
        kn_id: ObjectClasses(
            tuple(sorted(current[kn_id])),
            tuple(
                {
                    "class": entity_class,
                    "valid_from": instant(start),
                    "valid_to": None if end is None else instant(end),
                }
                for entity_class in sorted(found)
                for start, end in _joined(found[entity_class])
            ),
        )
        for kn_id, found in intervals.items()
    }


def _joined(intervals: list[_Interval]) -> list[_Interval]:
    """The statements of several records as one validity where they overlap or meet."""
    joined: list[_Interval] = []
    for start, end in sorted(intervals, key=lambda item: item[0]):
        if joined and (joined[-1][1] is None or start <= joined[-1][1]):
            last = joined[-1][1]
            until = None if last is None or end is None else max(last, end)
            joined[-1] = (joined[-1][0], until)
        else:
            joined.append((start, end))
    return joined


def class_attributes(
    class_id: str,
    contract: InterchangeContract,
    recorded: Mapping[str, dict[str, str]],
    held: Mapping[str, dict[str, str]],
) -> tuple[dict[str, str], ...]:
    """The attributes of one class: those recorded for the KN ID, else those that it holds now.

    A survivor can have a class only from the object that was merged into it.
    """
    spec = contract.classes_by_id.get(class_id)
    if spec is None:
        found = recorded or held
        return tuple(found[key] for key in sorted(found))
    own = {item.field_id for item in spec.attributes}
    found = {key: value for key, value in recorded.items() if key in own} or {
        key: value for key, value in held.items() if key in own
    }
    return tuple(found[key] for key in sorted(found))


def class_readings(
    class_id: str,
    classes: tuple[str, ...],
    contract: InterchangeContract,
    readings: Sequence[Reading],
) -> tuple[Reading, ...]:
    """The readings of one class. The first class also takes those that belong to none of them."""
    known = [item for item in classes if item in contract.classes_by_id]
    first = class_id == (known or list(classes))[0]
    found = []
    for item in readings:
        spec = contract.fields_by_id.get(item.field_id)
        owners = set(classes).intersection(() if spec is None else spec.classes)
        if class_id in owners or (first and not owners):
            found.append(item)
    return tuple(sorted(found, key=lambda item: item.field_id))
