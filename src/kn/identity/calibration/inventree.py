"""Replay archived InvenTree imports into identity calibration samples."""

from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from kn.archive import Archive
from kn.archive.catalog import manifests
from kn.archive.model import ArchiveError, Manifest
from kn.identity.calibration.listed import Listed, samples_from_listed
from kn.identity.calibration.model import Sample
from kn.interchange.inventree.imports.batch import IMPORT_BATCH, read

__all__ = ["Listed", "samples_from_archive", "samples_from_listed"]


def samples_from_archive(
    archive: Archive, *, source_ids: frozenset[str] | None = None
) -> tuple[Sample, ...]:
    rows: list[Sample] = []
    try:
        found = list(manifests(archive.root))
    except ArchiveError:
        return ()
    latest = _latest_imports(found, source_ids)
    for source_id, (_at, run_id) in sorted(latest.items()):
        key = next(
            manifest.batch
            for _directory, manifest in found
            if manifest.batch.source_id == source_id
            and manifest.batch.run_id == run_id
            and manifest.batch.batch_id == IMPORT_BATCH
        )
        collected = read(archive, key)
        listed = {
            name: {item_key: item.native for item_key, item in items.items()}
            for name, items in collected.items.items()
        }
        rows.extend(samples_from_listed(source_id, listed, observed_at=collected.fetched_at))
    return tuple(rows)


def _latest_imports(
    found: Sequence[tuple[Path, Manifest]], source_ids: frozenset[str] | None
) -> dict[str, tuple[datetime, str]]:
    latest: dict[str, tuple[datetime, str]] = {}
    for _directory, manifest in found:
        batch = manifest.batch
        if batch.batch_id != IMPORT_BATCH:
            continue
        if source_ids is not None and batch.source_id not in source_ids:
            continue
        previous = latest.get(batch.source_id)
        stamp = (manifest.last_capture_at, batch.run_id)
        if previous is None or stamp > previous:
            latest[batch.source_id] = stamp
    return latest
