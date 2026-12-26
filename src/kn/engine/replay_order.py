"""The order in which a rebuild replays archived batches: the order in which they were loaded.

Capture times do not give that order. A package carries its producer's date, a curated page copy the
time of the copy, and an archived batch can be loaded long after its fetch. The identity journal
recorded every load that stated something, and it decides which version is current, which claim
supersedes which, and so which review items were opened.
"""

import logging
import math
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from itertools import accumulate

from kn.archive.model import BatchKey, Metadata
from kn.identity.journal import Journal
from kn.identity.model import Seen, Version

_LOG = logging.getLogger(__name__)


def recorded_positions(journal: Journal) -> dict[str, int]:
    """Where the identity journal first cites each capture, by archive record ID."""
    recorded: dict[str, int] = {}
    for item in journal.state().events:
        if isinstance(item.payload, Version | Seen):
            recorded.setdefault(item.payload.archive_record_id, item.sequence)
    return recorded


def is_interchange(capture: Metadata) -> bool:
    return capture.batch.batch_id == "interchange" and capture.mime_type == "application/zip"


def as_loaded(captures: Iterable[Metadata], recorded: Mapping[str, int]) -> list[Metadata]:
    """Captures by the place of their batch in the order of loads; within a batch the order stays.

    A batch takes the first journal position of its captures. The batches of one source also keep
    their capture order, because a replay skips a batch older than its source's checkpoint. A package
    has no checkpoint, so only its position counts. One that the journal does not name comes last,
    because its replay records its versions now.
    """
    captures = list(captures)
    _report_ties(captures, recorded)
    positions: dict[BatchKey, float] = {}
    streams: dict[str, dict[BatchKey, datetime]] = {}
    for item in captures:
        found = recorded.get(item.record_id, math.inf)
        positions[item.batch] = min(found, positions.get(item.batch, math.inf))
        if not is_interchange(item):
            times = streams.setdefault(item.batch.source_id, {})
            times[item.batch] = max(item.fetched_at, times.get(item.batch, item.fetched_at))
    places = {batch: (position, 0) for batch, position in positions.items()}
    for times in streams.values():
        places.update(_stream_places(times, positions))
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
    times: Mapping[BatchKey, datetime], positions: Mapping[BatchKey, float]
) -> dict[BatchKey, tuple[float, int]]:
    """One source's batches in capture order, and in journal order where the times are equal.

    A batch that the journal does not name, such as an unchanged page, can still move the checkpoint,
    so it follows the batch before it. A batch recorded after a later capture, which needs a clock
    that was set back, goes before that capture.
    """
    ordered = sorted(times, key=lambda batch: (times[batch], positions[batch]))
    named = list(accumulate((positions[batch] for batch in reversed(ordered)), min))[::-1]
    places: dict[BatchKey, tuple[float, int]] = {}
    previous = 0.0
    for index, (batch, position) in enumerate(zip(ordered, named, strict=True)):
        if positions[batch] != math.inf:
            previous = position
        places[batch] = (previous, index)
    return places
