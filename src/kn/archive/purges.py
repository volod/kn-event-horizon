"""Durable intent to remove isolated archive objects, including after a restore."""

from collections import defaultdict
from collections.abc import Iterator
from hashlib import sha256
from pathlib import Path

from kn.archive.catalog import Catalog, Located
from kn.archive.files import (
    check_directories,
    checked_path,
    publish,
    read_small,
    source_lock,
    source_staging,
    staging,
    sync_directory,
    sync_publication,
    synced_write,
)
from kn.archive.model import (
    MAX_DESCRIPTOR,
    ArchiveError,
    Document,
    RecordID,
    Tombstone,
    VersionOne,
    decode,
    encode,
    record_directory,
)
from kn.keys.registry import Digest

_DIRECTORY = "purges"


class Purge(Document):
    version: VersionOne
    record_id: RecordID
    tombstone_sha256: Digest


def _path(root: Path, record_id: str) -> Path:
    return root / _DIRECTORY / (record_directory(record_id) + ".json")


def is_purged(root: Path, record_id: str) -> bool:
    """Whether the bytes of a capture were removed, or are being removed."""
    return _path(root, record_id).is_file()


def _receipt(stone: Tombstone) -> Purge:
    return Purge(
        version=1, record_id=stone.record_id, tombstone_sha256=sha256(encode(stone)).hexdigest()
    )


def persist_purge(root: Path, stone: Tombstone) -> None:
    """Called under the source lock after the tombstone is durable and before unlinks."""
    receipt = _receipt(stone)
    destination = _path(root, stone.record_id)
    check_directories(root, destination.parent)
    if destination.exists() or destination.is_symlink():
        if _read(destination) != receipt:
            raise ArchiveError("purge_tombstone")
        sync_publication(destination, root)
        return
    with staging(root, *source_staging(*stone.batch.parts()[:2])) as staged:
        pending = staged / destination.name
        synced_write(pending, encode(receipt))
        publish(pending, destination, root)


def _read(path: Path) -> Purge:
    if path.is_symlink() or not path.is_file():
        raise ArchiveError("purge_path")
    return decode(Purge, read_small(path, MAX_DESCRIPTOR), "purge_schema")


def recorded_purges(root: Path, catalog: Catalog) -> Iterator[Tombstone]:
    directory = root / _DIRECTORY
    check_directories(root, directory)
    if not directory.exists():
        return
    if not directory.is_dir():
        raise ArchiveError("purge_path")
    for path in sorted(directory.iterdir()):
        receipt = _read(path)
        stone = catalog.tombstones.get(receipt.record_id)
        if path != _path(root, receipt.record_id) or stone is None or receipt != _receipt(stone):
            raise ArchiveError("purge_tombstone")
        yield stone


def remaining_objects(located: Located) -> tuple[Path, ...]:
    return tuple(
        candidate
        for relative in located.objects()
        if (candidate := checked_path(located.directory, relative)).exists()
    )


def purge_objects(located: Located) -> None:
    for relative in located.objects():
        path = checked_path(located.directory, relative)
        if path.parent.is_dir():
            path.unlink(missing_ok=True)
            sync_directory(path.parent)


def reapply(root: Path, catalog: Catalog) -> list[str]:
    groups: dict[tuple[str, str], list[Tombstone]] = defaultdict(list)
    for stone in recorded_purges(root, catalog):
        groups[stone.batch.parts()[:2]].append(stone)
    removed = []
    for (domain, source), stones in sorted(groups.items()):
        with source_lock(root, domain, source):
            current = Catalog.load(root, domain=domain, source_id=source)
            for stone in stones:
                located = current.records.get(stone.record_id)
                if located is None:
                    continue
                if current.tombstones.get(stone.record_id) != stone:
                    raise ArchiveError("purge_tombstone")
                if remaining_objects(located):
                    persist_purge(root, stone)
                    removed.append(stone.record_id)
                purge_objects(located)
    return sorted(removed)
