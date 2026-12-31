"""When a source last showed what KN already holds.

A run that finds nothing new loads nothing, so neither the checkpoint nor the identity journal learns
its time, and a package run does not even archive its files. The time is kept in one small file for each
source in the archive root, so it outlives the capture and a rebuild of the database. Only an operator
replay reads it: a page older than this time would replace what the source showed later.
"""

import logging
from datetime import datetime
from pathlib import Path

from kn.archive.files import (
    publish,
    read_small,
    reclaim_staging,
    source_lock,
    source_staging,
    staging,
    synced_write,
)
from kn.archive.model import (
    MAX_DESCRIPTOR,
    ArchiveError,
    BatchKey,
    Document,
    Moment,
    VersionOne,
    decode,
    encode,
)

UNCHANGED_DIRECTORY = "unchanged"
_LOG = logging.getLogger(__name__)


class LastUnchanged(Document):
    version: VersionOne = 1
    # The last batch that was loaded when the source was read. The time says nothing about a later one.
    batch: BatchKey
    fetched_at: Moment


def unchanged_path(root: Path, source_id: str) -> Path:
    domain = source_id.partition(":")[0]
    return root / UNCHANGED_DIRECTORY / domain / f"{source_id}.json"


def last_unchanged(root: Path, batch: BatchKey) -> datetime | None:
    """When the source last showed the state that this batch left, if a run saw it again."""
    kept = _read(root, batch.source_id)
    return kept.fetched_at if kept is not None and kept.batch == batch else None


def record_unchanged(root: Path, batch: BatchKey, fetched_at: datetime, *, repair: bool) -> None:
    """Keep the latest time at which the source showed the state that this batch left.

    `repair` replaces an unreadable file, as a fetch of now may do. Its time can be later than that of
    an archived page, so a replay is refused instead.
    """
    path = unchanged_path(root, batch.source_id)
    scope = source_staging(batch.domain, batch.source_id)
    with source_lock(root, batch.domain, batch.source_id):
        try:
            known = last_unchanged(root, batch)
        except ArchiveError:
            if not repair:
                raise
            _LOG.warning("the unchanged time of %s is unreadable; it starts again", batch.source_id)
            known = None
        if known is not None and known >= fetched_at:
            return
        reclaim_staging(root, *scope)
        with staging(root, *scope) as staged:
            pending = staged / path.name
            synced_write(pending, encode(LastUnchanged(batch=batch, fetched_at=fetched_at)))
            publish(pending, path, root)


def _read(root: Path, source_id: str) -> LastUnchanged | None:
    path = unchanged_path(root, source_id)
    if path.is_symlink():
        raise ArchiveError("archive_symlink")
    if not path.exists():
        return None
    return decode(LastUnchanged, read_small(path, MAX_DESCRIPTOR), "last_unchanged")
