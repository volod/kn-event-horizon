"""Which archived imports a retention sweep loads, because a withdrawn one stated their objects.

An import whose lists did not change is archived and not loaded. Only one that is newer than every
loaded import can follow them: the ledger takes imports in the order of their captures. An object that
only an older one states returns with the next run, which lists its resource in full.
"""

from collections.abc import Collection
from pathlib import Path

from kn.archive import Archive
from kn.archive.catalog import is_withdrawn
from kn.archive.model import BatchKey
from kn.engine.replay import INSTANCE_BATCH
from kn.identity.journal import Journal
from kn.interchange.inventree.imports.batch import read
from kn.interchange.inventree.imports.recapture import last_captures


def kept_imports(
    archive: Archive,
    data_dir: Path,
    source_id: str,
    waiting: Collection[BatchKey],
    loaded: Collection[BatchKey],
) -> list[BatchKey]:
    """The newest imports that state an object which no kept capture of a loaded one states."""
    last = last_captures(Journal(data_dir).state(), source_id)
    lost = {
        record.key for record, capture in last.items() if is_withdrawn(archive.root, capture, None)
    }
    ended = max((archive.batch(key).last_capture_at for key in loaded), default=None)
    found: list[BatchKey] = []
    imports = [key for key in waiting if key.batch_id == INSTANCE_BATCH]
    imports.sort(key=lambda key: (archive.batch(key).last_capture_at, key.run_id), reverse=True)
    for key in imports:
        if not lost or (ended is not None and archive.batch(key).last_capture_at <= ended):
            break
        stated = _stated(archive, key)
        if lost & stated:
            found.append(key)
            lost -= stated
    return found[::-1]


def _stated(archive: Archive, key: BatchKey) -> set[str]:
    """The keys of the records that an archived import lists."""
    return {
        f"{resource}:{name}"
        for resource, items in read(archive, key).items.items()
        for name in items
    }
