"""The order in which a rebuild replays archived batches: the order in which they were loaded.

Capture times do not give that order. A curated page copy carries the time of the copy, and an
archived batch can be loaded long after its fetch. The identity journal recorded every load that
stated a record version, and it decides which version is current, which claim supersedes which, and so
which review items were opened. A load without a version also moves the checkpoint. The match events of
its records give its place, or the file of its source does (`kn.engine.first_runs`).
"""

import logging
import math
from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from datetime import datetime
from functools import cache, partial
from pathlib import Path
from types import MappingProxyType
from typing import Literal

from kn.archive.model import BatchKey, Metadata
from kn.engine.captures import SNAPSHOT_BATCH
from kn.engine.curated.archive import CURATED_BATCH
from kn.engine.first_runs import first_runs
from kn.identity.journal import Journal
from kn.identity.model import Match, Seen, Version

# Records the loads of kept copies by a retention sweep.
RENEWAL_ACTOR = "engine:retention"
# Records what a kept batch repeats, when a sweep could not load it: later batches were loaded before.
REPEAT_ACTOR = "engine:retention-repeats"
_LOG = logging.getLogger(__name__)
# The batches whose loads can state no record version and still have a place of their own.
_PLACED_BATCHES = frozenset({SNAPSHOT_BATCH, CURATED_BATCH})

# A journal position, and the turn of a silent load after it. Any other batch has the turn 0.
type Position = tuple[float, int]
# The position that a batch has or follows, whether it only follows it, and its capture order.
type Place = tuple[Position, bool, int]
# Journal positions start at 1.
_BEFORE_ALL: Position = (0.0, 0)
_NOWHERE: Position = (math.inf, 0)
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


def unstated_positions(captures: Iterable[Metadata], journal: Journal) -> dict[BatchKey, Position]:
    """Where the HTTP and curated batches were loaded that state no record version.

    A batch whose records were all left out has the position of its first match. One without a valid record
    comes after the position that the file of its source gives, in the order of that file.
    """
    matched: dict[str, int] = {}
    for item in journal.state().events:
        if isinstance(item.payload, Match):
            matched.setdefault(item.evidence, item.sequence)
    named = cache(partial(_silent_positions, journal.data_dir))
    found: dict[BatchKey, Position] = {}
    for capture in captures:
        batch = capture.batch
        if batch.batch_id not in _PLACED_BATCHES:
            continue
        if (position := matched.get(capture.record_id)) is not None:
            found[batch] = min((position, 0), found.get(batch, _NOWHERE))
        elif (silent := named(batch.source_id).get(batch.run_id)) is not None:
            found.setdefault(batch, silent)
    return found


def _silent_positions(data_dir: Path, source_id: str) -> dict[str, Position]:
    loads = first_runs(data_dir, source_id).silent
    return {item.run: (item.after, turn) for turn, item in enumerate(loads, 1)}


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
        names = named(source_id)
        if names.names_silent(run_id):
            found[capture.batch] = "loaded"
        elif run_id in names.rebuilding or (source_id not in known and run_id not in names.runs):
            # Another capture of the batch can be cited.
            found.setdefault(capture.batch, "first")
    return found


def as_loaded(
    captures: Iterable[Metadata],
    recorded: Mapping[str, int],
    repeating: Collection[str] = (),
    unstated: Mapping[BatchKey, Position] = MappingProxyType({}),
    whole: Collection[BatchKey] = (),
) -> list[Metadata]:
    """Captures by the place of their batch in the order of loads; within a batch the order stays.

    A batch takes the first journal position of its captures, or its `unstated` one. No other batch follows one whose captures
    are `repeating`, because it was captured before batches that were loaded earlier. The `whole` ones have
    no place in the journal, also when a stopped rebuild loaded some of them, so each rebuild repeats one order.
    """
    captures = list(captures)
    cited = {item.record_id for item in captures if item.batch in whole}
    recorded = {key: at for key, at in recorded.items() if key not in cited}
    unstated = {batch: at for batch, at in unstated.items() if batch not in whole}
    _report_ties(captures, recorded, unstated)
    streams: dict[str, dict[BatchKey, list[Metadata]]] = {}
    for item in captures:
        streams.setdefault(item.batch.source_id, {}).setdefault(item.batch, []).append(item)
    places: dict[BatchKey, Place] = {}
    for batches in streams.values():
        places.update(_stream_places(batches, recorded, repeating, unstated))
    return sorted(captures, key=lambda item: places[item.batch])


def _report_ties(
    captures: Sequence[Metadata], recorded: Mapping[str, int], placed: Collection[BatchKey]
) -> None:
    """Report runs of one source and instant whose place nothing tells.

    Nothing orders their loads, so they replay in the archive's order. Batches that state nothing,
    such as unchanged pages, are not affected. The batches of one run, such as the parts of an instance
    import, are one load.
    """
    named = {item.batch for item in captures if item.record_id in recorded} | set(placed)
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
    unstated: Mapping[BatchKey, Position],
) -> dict[BatchKey, Place]:
    """One source's batches in the order of their loads, whatever their capture times say.

    Nothing gives the place of a batch that was not loaded here. If its content equals that of a loaded
    batch, it is an unchanged page and follows that batch, so it is not loaded a second time. Any other
    one, such as a page of an archive without a history, follows the batch captured before it.
    """
    positions: dict[BatchKey, Position] = {}
    for batch, items in batches.items():
        stated = [recorded[item.record_id] for item in items if item.record_id in recorded]
        positions[batch] = (min(stated), 0) if stated else unstated.get(batch, _NOWHERE)
    loaded = {
        _content(items): positions[batch]
        for batch, items in batches.items()
        if positions[batch] != _NOWHERE
    }
    ordered = sorted(
        batches, key=lambda batch: (max(i.fetched_at for i in batches[batch]), positions[batch])
    )
    places: dict[BatchKey, Place] = {}
    previous = _BEFORE_ALL
    # The place of a repeating batch, for the other batches of its run.
    apart: dict[str, Position] = {}
    for index, batch in enumerate(ordered):
        named = positions[batch] != _NOWHERE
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
