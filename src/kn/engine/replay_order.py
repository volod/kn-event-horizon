"""The order in which a rebuild replays archived batches: the order in which they were loaded.

Capture times do not give that order. A curated page copy carries the time of the copy, and an
archived batch can be loaded long after its fetch. The identity journal recorded every load that
stated something, and it decides which version is current, which claim supersedes which, and so
which review items were opened.
"""

import logging
import math
from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from datetime import datetime
from functools import cache, partial
from typing import Literal

from kn.archive.model import BatchKey, Metadata
from kn.engine.first_runs import first_runs
from kn.identity.journal import Journal
from kn.identity.model import Seen, Version

# Records the loads of kept copies by a retention sweep.
RENEWAL_ACTOR = "engine:retention"
# Records what a kept batch repeats, when a sweep could not load it: later batches were loaded before.
REPEAT_ACTOR = "engine:retention-repeats"
_LOG = logging.getLogger(__name__)
# Journal positions start at 1.
_BEFORE_ALL = 0.0

# The journal position that a batch follows, whether it is unnamed there, and its capture order.
type Place = tuple[float, bool, int]
# How the identity journal knows a batch: a run loaded it, or a sweep did because it holds what a
# withdrawn one stated. `renewing` is the load by that sweep, which the journal does not name yet.
# `first` is a batch of a source without any history here: a new installation loads its archive. A batch
# that a run of this installation archived before the first load is not one, because its load failed.
type Journaled = Literal["loaded", "renewed", "renewing", "first"] | None
RENEWALS = frozenset({"renewed", "renewing"})
type Content = frozenset[tuple[str, str, str, str]]


def recorded_positions(journal: Journal) -> dict[str, int]:
    """Where the identity journal first cites each capture, by archive record ID."""
    recorded: dict[str, int] = {}
    for item in journal.state().events:
        if isinstance(item.payload, Version | Seen):
            recorded.setdefault(item.payload.archive_record_id, item.sequence)
    return recorded


def repeating_captures(journal: Journal) -> frozenset[str]:
    """The captures that only stand for withdrawn ones. Their batches were never loaded."""
    actors: dict[str, set[str]] = {}
    for item in journal.state().events:
        if isinstance(item.payload, Version | Seen):
            actors.setdefault(item.payload.archive_record_id, set()).add(item.actor)
    return frozenset(key for key, found in actors.items() if found == {REPEAT_ACTOR})


def journaled_batches(captures: Iterable[Metadata], journal: Journal) -> dict[BatchKey, Journaled]:
    """How the identity journal cites each batch that it knows. The first event of a batch tells.

    An interrupted load can have journaled matches only, which name their capture as evidence. A loaded
    page without a valid record has no event, and the file of its source names it.
    """
    state = journal.state()
    actors: dict[str, str] = {}
    for item in state.events:
        actors.setdefault(item.evidence, item.actor)
        if isinstance(item.payload, Version | Seen):
            actors.setdefault(item.payload.archive_record_id, item.actor)
    known = {version.record.source for version in state.versions.values()}
    # Read once for each source, and only for one with a batch that the journal does not cite.
    named = cache(partial(first_runs, journal.data_dir))
    found: dict[BatchKey, Journaled] = {}
    for capture in captures:
        if (actor := actors.get(capture.record_id)) is not None:
            found[capture.batch] = "renewed" if actor == RENEWAL_ACTOR else "loaded"
            continue
        source_id, run_id = capture.batch.source_id, capture.batch.run_id
        if run_id in named(source_id).silent:
            found[capture.batch] = "loaded"
        elif source_id not in known and run_id not in named(source_id).runs:
            found[capture.batch] = "first"
    return found


def as_loaded(
    captures: Iterable[Metadata], recorded: Mapping[str, int], repeating: Collection[str] = ()
) -> list[Metadata]:
    """Captures by the place of their batch in the order of loads; within a batch the order stays.

    A batch takes the first journal position of its captures. No other batch follows one whose captures
    are `repeating`, because it was captured before batches that were loaded earlier.
    """
    captures = list(captures)
    _report_ties(captures, recorded)
    streams: dict[str, dict[BatchKey, list[Metadata]]] = {}
    for item in captures:
        streams.setdefault(item.batch.source_id, {}).setdefault(item.batch, []).append(item)
    places: dict[BatchKey, Place] = {}
    for batches in streams.values():
        places.update(_stream_places(batches, recorded, repeating))
    return sorted(captures, key=lambda item: places[item.batch])


def _report_ties(captures: Sequence[Metadata], recorded: Mapping[str, int]) -> None:
    """Report runs of one source and instant that the journal does not name.

    Nothing orders their loads, so they replay in the archive's order. Batches that state nothing,
    such as unchanged pages, are not affected. The batches of one run, such as the parts of an instance
    import, are one load.
    """
    named = {item.batch for item in captures if item.record_id in recorded}
    times: dict[BatchKey, datetime] = {}
    for item in captures:
        times[item.batch] = max(item.fetched_at, times.get(item.batch, item.fetched_at))
    runs = {
        (batch.source_id, time, batch.run_id) for batch, time in times.items() if batch not in named
    }
    tied = Counter((source_id, time) for source_id, time, _ in runs)
    for (source_id, time), count in tied.items():
        if count > 1:
            _LOG.warning(
                "%d runs of %s captured at %s are not in the identity journal; "
                "they replay in archive order",
                count,
                source_id,
                time.isoformat(),
            )


def _stream_places(
    batches: Mapping[BatchKey, Sequence[Metadata]],
    recorded: Mapping[str, int],
    repeating: Collection[str],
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
    # The place of a repeating batch, for the other batches of its run.
    apart: dict[str, float] = {}
    for index, batch in enumerate(ordered):
        named = positions[batch] != math.inf
        if named and any(item.record_id in repeating for item in batches[batch]):
            apart[batch.run_id] = positions[batch]
        elif named:
            previous = positions[batch]
        follows = apart.get(batch.run_id, previous)
        position = positions[batch] if named else loaded.get(_content(batches[batch]), follows)
        places[batch] = (position, not named, index)
    return places


def _content(items: Iterable[Metadata]) -> Content:
    """What a load of the batch would read: its payloads and the versions that parse them."""
    return frozenset(
        (item.key, item.payload_sha256, item.config_sha256, item.code_sha256) for item in items
    )
