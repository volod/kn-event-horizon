"""The order in which a rebuild replays archived batches: the order in which they were loaded.

Capture times do not give that order. A curated page copy carries the time of the copy, and an
archived batch can be loaded long after its fetch. The identity journal recorded every load that
stated something, and it decides which version is current, which claim supersedes which, and so
which review items were opened.
"""

import logging
import math
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime

from kn.archive.model import BatchKey, Metadata
from kn.identity.journal import Journal
from kn.identity.model import Seen, Version

_LOG = logging.getLogger(__name__)
# Journal positions start at 1.
_BEFORE_ALL = 0.0

# The journal position that a batch follows, whether it is unnamed there, and its capture order.
type Place = tuple[float, bool, int]
type Content = frozenset[tuple[str, str, str, str]]


def recorded_positions(journal: Journal) -> dict[str, int]:
    """Where the identity journal first cites each capture, by archive record ID."""
    recorded: dict[str, int] = {}
    for item in journal.state().events:
        if isinstance(item.payload, Version | Seen):
            recorded.setdefault(item.payload.archive_record_id, item.sequence)
    return recorded


def as_loaded(captures: Iterable[Metadata], recorded: Mapping[str, int]) -> list[Metadata]:
    """Captures by the place of their batch in the order of loads; within a batch the order stays.

    A batch takes the first journal position of its captures.
    """
    captures = list(captures)
    _report_ties(captures, recorded)
    streams: dict[str, dict[BatchKey, list[Metadata]]] = {}
    for item in captures:
        streams.setdefault(item.batch.source_id, {}).setdefault(item.batch, []).append(item)
    places: dict[BatchKey, Place] = {}
    for batches in streams.values():
        places.update(_stream_places(batches, recorded))
    return sorted(captures, key=lambda item: places[item.batch])


def _report_ties(captures: Sequence[Metadata], recorded: Mapping[str, int]) -> None:
    """Report batches of one source and instant that the journal does not name.

    Nothing orders their loads, so they replay in the archive's order. Batches that state nothing,
    such as unchanged pages, are not affected.
    """
    named = {item.batch for item in captures if item.record_id in recorded}
    times: dict[BatchKey, datetime] = {}
    for item in captures:
        times[item.batch] = max(item.fetched_at, times.get(item.batch, item.fetched_at))
    tied = Counter((batch.source_id, time) for batch, time in times.items() if batch not in named)
    for (source_id, time), count in tied.items():
        if count > 1:
            _LOG.warning(
                "%d batches of %s captured at %s are not in the identity journal; "
                "they replay in archive order",
                count,
                source_id,
                time.isoformat(),
            )


def _stream_places(
    batches: Mapping[BatchKey, Sequence[Metadata]], recorded: Mapping[str, int]
) -> dict[BatchKey, Place]:
    """One source's batches in journal order, whatever their capture times say.

    The journal does not name a batch that stated nothing. If its content equals that of a loaded
    batch, it is an unchanged page and follows that batch, so it is not loaded a second time. Any other
    one, such as an empty listing, can move the checkpoint and follows the batch captured before it.
    """
    positions = {
        batch: min(recorded.get(item.record_id, math.inf) for item in items)
        for batch, items in batches.items()
    }
    loaded = {
        _content(items): positions[batch]
        for batch, items in batches.items()
        if positions[batch] != math.inf
    }
    ordered = sorted(
        batches, key=lambda batch: (max(i.fetched_at for i in batches[batch]), positions[batch])
    )
    places: dict[BatchKey, Place] = {}
    previous = _BEFORE_ALL
    for index, batch in enumerate(ordered):
        named = positions[batch] != math.inf
        if named:
            previous = positions[batch]
        position = previous if named else loaded.get(_content(batches[batch]), previous)
        places[batch] = (position, not named, index)
    return places


def _content(items: Iterable[Metadata]) -> Content:
    """What a load of the batch would read: its payloads and the versions that parse them."""
    return frozenset(
        (item.key, item.payload_sha256, item.config_sha256, item.code_sha256) for item in items
    )
