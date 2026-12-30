"""Which reading represents a field that several statements state.

The choice reads times, conditions and content. A claim key, a record ID or a version ID never takes
part. A tie that no rule decides leaves the field out, and the caller reports it.
"""

from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from datetime import UTC, datetime

from kn.contracts.model import canonical
from kn.instants import read
from kn.interchange.export.model import Reading

DISPUTED = "statements of one time disagree on this field"
CONDITION_SETS = "a record holds one condition set of a field"
_UNKNOWN = datetime.min.replace(tzinfo=UTC)
_NOT_STATED, _EMPTIED, _MISSING, _VALUE = range(4)


def changed(reading: Reading) -> datetime:
    """The instant of a statement. Text does not order fractions of a second."""
    if reading.changed_at is None:
        return _UNKNOWN
    return read(reading.changed_at)


def latest[T](items: Iterable[T], reading: Callable[[T], Reading]) -> T | None:
    """The newest statement of one field and condition set, or None when the newest disagree.

    At one time a value stands before a missing reason, that before an emptied field, and that before
    one the source does not state. Values or reasons of one time must agree. Of statements with equal
    content the first by citation stands, then the first given, so pass them in journal order.
    """
    held = list(items)
    newest = max(changed(reading(item)) for item in held)
    held = [item for item in held if changed(reading(item)) == newest]
    strongest = max(_strength(reading(item)) for item in held)
    held = [item for item in held if _strength(reading(item)) == strongest]
    first = _content(reading(held[0]))
    if strongest >= _MISSING and any(_content(reading(item)) != first for item in held):
        return None
    return min(held, key=lambda item: citation(reading(item)))


def declaration_rank(readings: Iterable[Reading]) -> list[tuple[datetime, int]]:
    """Compare whole declarations by their newest statements first, then the remaining ones."""
    return sorted(((changed(item), _strength(item)) for item in readings), reverse=True)


def one_per_field(readings: Sequence[Reading]) -> tuple[tuple[Reading, ...], tuple[Reading, ...]]:
    """The reading that stands for each field of an object, and the readings left out.

    An object record and a counterpart object hold one reading of a field. Of several condition
    sets the reading without conditions is the general one; without it no rule prefers one.
    """
    fields: dict[str, list[Reading]] = defaultdict(list)
    for item in readings:
        fields[item.field_id].append(item)
    kept: list[Reading] = []
    left: list[Reading] = []
    for items in fields.values():
        general = items if len(items) == 1 else [item for item in items if not item.conditions]
        chosen = general[0] if len(general) == 1 else None
        if chosen is not None:
            kept.append(chosen)
        left.extend(item for item in items if item is not chosen)
    return tuple(kept), tuple(left)


def _content(reading: Reading) -> tuple[object, ...]:
    return (
        reading.value,
        reading.missing_reason,
        reading.unit,
        reading.qualifier,
        reading.has_validity,
        reading.valid_from,
        reading.valid_to,
    )


def _strength(reading: Reading) -> int:
    if reading.has_value:
        return _VALUE
    if reading.change == "emptied":
        return _EMPTIED
    return _NOT_STATED if reading.missing_reason is None else _MISSING


def citation(reading: Reading) -> str:
    """What tells equal statements apart besides their keys."""
    origin = "" if reading.provenance is None else reading.provenance["origin_uri"]
    return canonical([reading.source_id, reading.rights, origin])
