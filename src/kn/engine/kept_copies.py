"""Load the kept copy of a withdrawn page, so that a value stays while one capture of it is kept.

A run that finds a page unchanged archives it and loads nothing, so no claim cites that capture. When
the capture that was loaded is withdrawn, the newest kept copy of it takes over. The load goes
through the path of a rebuild, and its journal events name the sweep as their actor.
"""

import logging
from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Mapping
from datetime import datetime
from functools import partial
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.archive.model import BatchKey, Manifest, Metadata, Tombstone
from kn.contracts.model import Contract
from kn.engine.attempts import reserve_idle_source
from kn.engine.packages.bundle import PACKAGE_MIME
from kn.engine.replay import INSTANCE_BATCH, restore_batch
from kn.engine.replay_order import recorded_positions
from kn.engine.retained import is_batch_retained
from kn.engine.state import BATCHES, state_table
from kn.identity.journal import Journal

_LOG = logging.getLogger(__name__)

type Content = frozenset[tuple[str, str]]
type Copies = Mapping[BatchKey, list[Metadata]]
# Loads one kept copy.
type Load = Callable[[], object]


def load_kept_copies(
    connection: Connection, data_dir: Path, archive: Archive, contracts: tuple[Contract, ...]
) -> int:
    """Load one kept copy for each withdrawn page that has any. Return how many were loaded."""
    recorded = recorded_positions(Journal(data_dir))
    gone: dict[str, list[Tombstone]] = defaultdict(list)
    for stone in archive.tombstones():
        if stone.record_id in recorded:
            gone[stone.batch.source_id].append(stone)
    count = 0
    for source, copies in sorted(_captures(archive, gone).items()):
        found = _chosen(connection, data_dir, archive, contracts, source, gone[source], copies)
        if found and not reserve_idle_source(connection, source):
            _LOG.info("a run of %s is open; the next sweep loads its kept copies", source)
            continue
        for renew in found:
            renew()
        count += len(found)
    return count


def _captures(archive: Archive, sources: Collection[str]) -> dict[str, Copies]:
    """The kept captures of the sources by batch. A package has no unchanged copies."""
    found: dict[str, dict[BatchKey, list[Metadata]]] = {}
    for item in archive.iter_metadata() if sources else ():
        if item.batch.source_id in sources and item.mime_type != PACKAGE_MIME:
            batches = found.setdefault(item.batch.source_id, {})
            batches.setdefault(item.batch, []).append(item)
    return dict(found)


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

    loaded = _loaded(connection, source_id)
    if all(batch.batch_id != INSTANCE_BATCH for batch in copies):
        batches = {stone.batch for stone in gone}
        return [partial(whole, batch) for batch in _missing(archive, batches, copies, loaded)]
    from kn.interchange.inventree.imports.kept import kept_imports

    waiting = copies.keys() - loaded
    kept = kept_imports(connection, data_dir, archive, contracts, source_id, waiting, loaded, gone)
    return [item.repeat or partial(whole, item.key) for item in kept]


def _loaded(connection: Connection, source_id: str) -> set[BatchKey]:
    table = state_table(BATCHES)
    query = sa.select(table.c.archive_run_id, table.c.archive_batch_id).filter_by(
        source_id=source_id
    )
    domain = source_id.partition(":")[0]
    return {
        BatchKey(domain=domain, source_id=source_id, run_id=str(run_id), batch_id=str(batch_id))
        for run_id, batch_id in connection.execute(query)
    }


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
