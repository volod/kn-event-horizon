"""Load the kept copy of a withdrawn page, so that a value stays while one capture of it is kept.

A run that finds a page unchanged archives it and loads nothing, so no claim cites that capture. When
the capture that was loaded is withdrawn, the newest kept copy of it takes over. The load goes
through the path of a rebuild, and its journal events name the sweep as their actor.
"""

import logging
from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from pathlib import Path

from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.archive.model import BatchKey, Manifest, Metadata, Tombstone
from kn.contracts.model import Contract
from kn.engine.attempts import reserve_idle_source
from kn.engine.packages.bundle import PACKAGE_MIME
from kn.engine.replay import INSTANCE_BATCH, restore_batch
from kn.engine.replay_order import recorded_positions
from kn.engine.retained import is_batch_retained
from kn.engine.snapshot_state import loaded_batches
from kn.identity.journal import Journal

_LOG = logging.getLogger(__name__)

type Content = frozenset[tuple[str, str]]
type Copies = Mapping[BatchKey, list[Metadata]]
# Loads one kept copy.
type Load = Callable[[], object]


@dataclass(frozen=True, slots=True)
class KeptCopies:
    loaded: int
    # Sources without kept copies, because the redaction refuses one of their captures.
    unread: tuple[str, ...]


def load_kept_copies(
    connection: Connection, data_dir: Path, archive: Archive, contracts: tuple[Contract, ...]
) -> KeptCopies:
    """Load one kept copy for each withdrawn page that has any.

    A source with a capture that the redaction refuses gets none: what that capture stated is unknown,
    so an older copy could bring back what it ended. The next sweep after its withdrawal loads them.
    """
    recorded = recorded_positions(Journal(data_dir))
    gone: dict[str, list[Tombstone]] = defaultdict(list)
    for stone in archive.tombstones():
        if stone.record_id in recorded:
            gone[stone.batch.source_id].append(stone)
    count, unread = 0, set[str]()
    kept = _captures(archive, gone, unread)
    for source, copies in sorted(kept.items()):
        found = _chosen(connection, data_dir, archive, contracts, source, gone[source], copies)
        if found and not reserve_idle_source(connection, source):
            _LOG.info("a run of %s is open; the next sweep loads its kept copies", source)
            continue
        for renew in found:
            renew()
        count += len(found)
    return KeptCopies(count, tuple(sorted(unread)))


def _captures(archive: Archive, sources: Collection[str], unread: set[str]) -> dict[str, Copies]:
    """The kept captures of the sources by batch. A package has no unchanged copies.

    A source with a capture that the redaction refuses goes to `unread` instead.
    """
    found: dict[str, dict[BatchKey, list[Metadata]]] = {}
    if not sources:
        return {}
    for item in archive.iter_metadata(sources, lambda located: unread.add(located.batch.source_id)):
        if item.mime_type != PACKAGE_MIME:
            batches = found.setdefault(item.batch.source_id, {})
            batches.setdefault(item.batch, []).append(item)
    return {source: batches for source, batches in found.items() if source not in unread}


def _chosen(
    connection: Connection,
    data_dir: Path,
    archive: Archive,
    contracts: tuple[Contract, ...],
    source_id: str,
    gone: Collection[Tombstone],
    copies: Copies,
) -> list[Load]:
    """The kept copies of a source to load, in the order of their captures."""

    def whole(batch: BatchKey) -> None:
        # The first capture that stands for the batch loads it whole.
        any(
            restore_batch(connection, data_dir, contracts, archive, item, "renewing")
            for item in copies[batch]
        )

    loaded = loaded_batches(connection, source_id)
    if all(batch.batch_id != INSTANCE_BATCH for batch in copies):
        batches = {stone.batch for stone in gone}
        return [partial(whole, batch) for batch in _missing(archive, batches, copies, loaded)]
    from kn.interchange.inventree.imports.kept import kept_imports

    waiting = copies.keys() - loaded
    kept = kept_imports(connection, data_dir, archive, contracts, source_id, waiting, loaded, gone)
    return [item.repeat or partial(whole, item.key) for item in kept]


def _missing(
    archive: Archive, gone: Iterable[BatchKey], copies: Copies, loaded: Collection[BatchKey]
) -> list[BatchKey]:
    """The newest whole copy of each withdrawn batch, unless a later loaded one says the same."""
    latest: dict[Content, datetime] = {}
    for batch in gone:
        manifest = archive.batch(batch)
        content, at = _content(manifest), manifest.last_capture_at
        latest[content] = max(at, latest.get(content, at))
    found: dict[Content, tuple[datetime, BatchKey]] = {}
    covered: set[Content] = set()
    for batch in copies:
        manifest = archive.batch(batch)
        content, at = _content(manifest), manifest.last_capture_at
        if content not in latest or at <= latest[content]:
            continue
        if not is_batch_retained(archive, batch):
            continue
        if batch in loaded:
            covered.add(content)
        elif content not in found or found[content][0] < at:
            found[content] = at, batch
    kept = sorted(
        (at, batch.run_id, batch)
        for content, (at, batch) in found.items()
        if content not in covered
    )
    return [batch for _, _, batch in kept]


def _content(manifest: Manifest) -> Content:
    """What the batch holds. The manifest keeps these digests after a withdrawal."""
    return frozenset((item.key, item.payload_sha256) for item in manifest.captures)
