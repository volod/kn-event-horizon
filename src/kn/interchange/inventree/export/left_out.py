"""The values of mapped fields that a plan leaves out: no rule decides them, or they have no place.

Each is named by its object, field and reason, never by its value.
"""

from collections import Counter, defaultdict
from collections.abc import Iterator, Sequence

from kn.evidence.ranking import Audience
from kn.interchange.export.declarations import OTHER_READING
from kn.interchange.export.evidenced import permitted
from kn.interchange.export.model import Reading, Snapshot
from kn.interchange.export.ties import CONDITION_SETS, DISPUTED, SET_MEMBERS, general_readings
from kn.interchange.inventree.export.choose import readable
from kn.interchange.inventree.export.model import Undecided
from kn.interchange.inventree.profiles import InventreeProfile

# An observation that ties, or a reading beside the one that the observation holds.
_UNUSED = frozenset({DISPUTED, OTHER_READING})
NO_FLAG = "InvenTree has no flag of its own for this value"


def undecided(
    snapshot: Snapshot, adapter: InventreeProfile, audience: Audience
) -> tuple[tuple[Undecided, ...], int]:
    """What the plan leaves out, and how many readings with other conditions rights excluded.

    `collect` counts the excluded readings that stand for their field.
    """
    fields, flags = _fields(adapter), _flags(adapter)
    excluded = 0
    found: Counter[tuple[str, str, str, str]] = Counter()
    for item in snapshot.objects:
        counts, withheld = _of_object(item.readings, fields[item.class_id], flags, audience)
        excluded += withheld
        for (field_id, reason), count in counts.items():
            found[item.class_id, item.kn_id, field_id, reason] += count
    for loss in snapshot.omissions:
        if loss.reason in _UNUSED and loss.field_id in fields[loss.class_id or ""]:
            found[loss.class_id or "", loss.kn_id or "", loss.field_id or "", loss.reason] += 1
    return tuple(Undecided(*key, count) for key, count in sorted(found.items()) if count), excluded


def _of_object(
    readings: Sequence[Reading], mapped: set[str], flags: dict[str, set[object]], audience: Audience
) -> tuple[Counter[tuple[str, str]], int]:
    """The values that one object leaves out, by field and reason, and how many rights excluded."""
    held, left = general_readings([item for item in readings if item.field_id in mapped])
    shown = [item for item in left if permitted(item, audience)]
    counts = Counter((item.field_id, CONDITION_SETS) for item in shown)
    for field_id, reason, count in _unplaced(held, flags, audience):
        counts[field_id, reason] += count
    return counts, len(left) - len(shown)


def _unplaced(
    held: dict[str, tuple[Reading, ...]], flags: dict[str, set[object]], audience: Audience
) -> Iterator[tuple[str, str, int]]:
    """The members of set fields without a place: a flag holds its own value, a field holds one."""
    for field_id, readings in held.items():
        values: list[object] = []
        for item in readable((row for row in readings if row.member), audience)[0]:
            if item.value not in values:
                values.append(item.value)
        if field_id in flags:
            yield field_id, NO_FLAG, sum(value not in flags[field_id] for value in values)
        else:
            yield field_id, SET_MEMBERS, len(values[1:])


def _fields(adapter: InventreeProfile) -> dict[str, set[str]]:
    """The mapped fields of each class."""
    found: dict[str, set[str]] = defaultdict(set)
    for resource in adapter.resources:
        if resource.class_id is not None:
            native = {mapping.field_id for mapping in resource.fields}
            found[resource.class_id] |= native | {*resource.metadata, *resource.parameters}
    return found


def _flags(adapter: InventreeProfile) -> dict[str, set[object]]:
    """The value that each flag of a field holds."""
    found: dict[str, set[object]] = defaultdict(set)
    for mapping in (row for resource in adapter.resources for row in resource.fields):
        if mapping.values:
            found[mapping.field_id].add(mapping.values[0])
    return dict(found)
