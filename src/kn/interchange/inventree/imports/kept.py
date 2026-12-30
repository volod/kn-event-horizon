"""Which archived imports a retention sweep uses, because a withdrawn one stated their objects.

An import whose lists did not change is archived and not loaded. One that is newer than every loaded
import can follow them, and is loaded. The exchange ledger takes imports in the order of their captures,
so an older one only states again what the withdrawn import stated.
"""

from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from pathlib import Path

from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.archive.model import BatchKey, Tombstone
from kn.contracts.model import Contract
from kn.identity.journal import Journal
from kn.identity.tracking.delivery import Delivery
from kn.interchange.inventree.imports.batch import IMPORT_BATCH, complete_listing, read
from kn.interchange.inventree.imports.gaps import Gap, end_at_listings, find_gaps
from kn.interchange.inventree.imports.load import Import
from kn.interchange.inventree.imports.repeated import has_object, repeats, state_again
from kn.interchange.inventree.imports.source import archived_source
from kn.interchange.load import load
from kn.quality.project_root import discover_project_root


@dataclass(frozen=True, slots=True)
class KeptImport:
    key: BatchKey
    # How an older import states again what is missing. A newer one is loaded instead.
    repeat: Callable[[], int] | None = None


def kept_imports(
    connection: Connection,
    data_dir: Path,
    archive: Archive,
    contracts: tuple[Contract, ...],
    source_id: str,
    waiting: Collection[BatchKey],
    loaded: Collection[BatchKey],
    gone: Collection[Tombstone],
) -> list[KeptImport]:
    """The newest imports that state what no kept capture of a loaded one does, oldest first.

    `gone` are the withdrawn captures that the identity journal names. A database that was rebuilt since
    does not know their imports.
    """
    state = Journal(data_dir).state()
    imports = _instants(archive, waiting)
    captures = {stone.record_id for stone in gone}
    gaps = _bounded(archive, find_gaps(state, source_id, captures), imports.values(), loaded)
    named = {*loaded, *(stone.batch for stone in gone)}
    ended = max(archive.batch(key).last_capture_at for key in named)
    found: list[KeptImport] = []
    for key in sorted(imports, key=lambda key: (imports[key], key.run_id), reverse=True):
        at = imports[key]
        wanted = {gap.key: gap.version_id for gap in gaps if gap.spans(at)}
        if not wanted:
            continue
        item = _open(connection, data_dir, archive, key)
        stated = list(filter(partial(has_object, state), repeats(item, wanted)))
        if stated:
            repeat = partial(state_again, item, archive, contracts, stated, restoring=False)
            found.append(KeptImport(key, None if at > ended else repeat))
            gaps = _left(gaps, stated, at)
    return found[::-1]


def _instants(archive: Archive, keys: Iterable[BatchKey]) -> dict[BatchKey, datetime]:
    """When each import among the batches ended."""
    return {key: archive.batch(key).last_capture_at for key in keys if key.batch_id == IMPORT_BATCH}


def _open(connection: Connection, data_dir: Path, archive: Archive, key: BatchKey) -> Import:
    collected, root = read(archive, key), discover_project_root()
    source = archived_source(collected.config, collected.adapter, key.source_id)
    return Import(connection, root, data_dir, source, collected, load(root))


def _left(gaps: Iterable[Gap], stated: Iterable[Delivery], at: datetime) -> list[Gap]:
    """The gaps that an import of this instant did not fill."""
    filled = {row.record.key for row in stated}
    return [gap for gap in gaps if gap.key not in filled or not gap.spans(at)]


def _bounded(
    archive: Archive,
    gaps: Iterable[Gap],
    times: Collection[datetime],
    loaded: Iterable[BatchKey],
) -> list[Gap]:
    """The gaps with a kept import in them. The complete listings of loaded imports end them."""
    reachable = [gap for gap in gaps if any(map(gap.spans, times))]
    if not reachable:
        return []
    listings = (complete_listing(archive, key) for key in loaded if key.batch_id == IMPORT_BATCH)
    return list(end_at_listings(reachable, (item for item in listings if item is not None)))
