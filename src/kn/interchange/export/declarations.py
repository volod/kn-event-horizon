"""Choose the one declaration that an observation or a relation record holds.

The fields of one reading belong together: a value of one source record beside the qualifier or the
currency of another one says what neither says, also when both are of one source. So one source record
is the declaration, with the metadata of the same object. Each other one that says something else is
reported.
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import datetime

from kn.identity.model import SourceKey
from kn.interchange.export.model import ExportLoss, Statement
from kn.interchange.export.ties import (
    DISPUTED,
    changed,
    citation,
    content,
    declaration_rank,
    latest,
)
from kn.interchange.record_parts import whole_object

OTHER_READING = "a record holds one reading, and another one states this field otherwise"
# The fields that hold what an observation says. The others describe it.
_VALUES = frozenset(
    {
        "price.unit_price",
        "stock.quantity",
        "leadtime.factory_days",
        "parameter.raw_value",
        "parameter.value_text",
        "parameter.min",
        "parameter.typ",
        "parameter.max",
    }
)
_OBSERVED_AT = ".observed_at"

# Whether a declaration has its value, and whether it has any field.
type Held = tuple[bool, bool]
type Rank = tuple[Held, datetime]


def declared(
    kn_id: str,
    class_id: str,
    stated: Sequence[Statement],
    omissions: list[ExportLoss],
) -> tuple[Statement, ...]:
    """The fields of the one declaration that stands, and a report of what another one states otherwise.

    The newest record of a source speaks for it, also when it has no value any more: an older one can be
    of an object that the source has deleted. Of several sources one that still has a value stands, and
    then the one with the latest revision. Ties are checked for disputed fields before citation and
    journal order choose. No gap is filled from a competing declaration.
    """
    held: dict[SourceKey, list[Statement]] = defaultdict(list)
    for item in stated:
        held[whole_object(item.record)].append(item)
    if len(held) == 1:
        return _current(kn_id, class_id, stated, omissions)
    tied = _standing({key: _rank(items) for key, items in held.items()})
    candidates = [item for item in stated if whole_object(item.record) in tied]
    if not (items := _current(kn_id, class_id, candidates, omissions)):
        return ()
    chosen = tied[0]
    if len(tied) > 1:
        chosen = whole_object(_preferred(candidates, [held[key] for key in tied]).record)
        items = _current(kn_id, class_id, held[chosen], omissions)
    lost = _lost(items, [group for key, group in held.items() if key != chosen])
    omissions.extend(ExportLoss(OTHER_READING, class_id, kn_id, key) for key in lost)
    return items


def _standing(ranks: Mapping[SourceKey, Rank]) -> list[SourceKey]:
    """The records that can stand: the newest of each source, and of these the first by value and time."""
    newest: dict[str, tuple[datetime, Held]] = {}
    for key, (held, at) in ranks.items():
        newest[key.source] = max(newest.get(key.source, (at, held)), (at, held))
    spoken = {key: rank for key, rank in ranks.items() if rank[::-1] == newest[key.source]}
    best = max(spoken.values())
    return [key for key, rank in spoken.items() if rank == best]


def _rank(items: Sequence[Statement]) -> Rank:
    """Whether a declaration still has its value, or any field at all, and when it last changed."""
    valued = {key for key, item in _newest(items).items() if item is None or item.reading.has_value}
    return (bool(valued & _VALUES), bool(valued)), _revised(items)


def _preferred(candidates: Sequence[Statement], tied: Sequence[Sequence[Statement]]) -> Statement:
    """Break a tie between declarations revised at one time without comparing their keys.

    Return the latest statement of the one that is taken."""
    ranks = [declaration_rank(item.reading for item in items) for items in tied]
    best = [items for items, rank in zip(tied, ranks, strict=True) if rank == max(ranks)]
    newest = _revised(candidates)
    revised = [item for item in candidates if changed(item.reading) == newest]
    return min(
        (item for item in revised if any(item in items for items in best)),
        key=lambda item: citation(item.reading),
    )


def _revised(items: Sequence[Statement]) -> datetime:
    return max(changed(item.reading) for item in items)


def _lost(written: Sequence[Statement], others: Sequence[Sequence[Statement]]) -> list[str]:
    """The fields that other declarations state otherwise, once for each. The time of an observation
    alone makes no other reading."""
    shown = {item.field_id: content(item.reading) for item in written}
    return [
        key
        for items in others
        for key, item in _newest(items).items()
        if not key.endswith(_OBSERVED_AT)
        and (item is None or item.reading.has_value)
        and (item is None or content(item.reading) != shown.get(key))
    ]


def _newest(items: Sequence[Statement]) -> dict[str, Statement | None]:
    """The latest statement of each field, or none for a field whose latest ones disagree."""
    stated: dict[str, list[Statement]] = defaultdict(list)
    for item in items:
        stated[item.field_id].append(item)
    return {key: latest(stated[key], lambda item: item.reading) for key in sorted(stated)}


def _current(
    kn_id: str, class_id: str, items: Sequence[Statement], omissions: list[ExportLoss]
) -> tuple[Statement, ...]:
    """The current statement of each field, or none when the latest of a field disagree."""
    chosen = _newest(items)
    disputed = [key for key, item in chosen.items() if item is None]
    omissions.extend(ExportLoss(DISPUTED, class_id, kn_id, key) for key in disputed)
    return () if disputed else tuple(item for item in chosen.values() if item is not None)
