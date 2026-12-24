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
    for source_id, run_id in sorted(latest.items()):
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
) -> dict[str, str]:
    """Each source's import that captured last, then started last; a run ID never decides."""
    latest: dict[str, tuple[tuple[datetime, datetime], list[str]]] = {}
    for _directory, manifest in found:
        batch = manifest.batch
        if batch.batch_id != IMPORT_BATCH:
            continue
        if source_ids is not None and batch.source_id not in source_ids:
            continue
        previous = latest.get(batch.source_id)
        times = (manifest.last_capture_at, manifest.first_capture_at)
        if previous is None or times > previous[0]:
            latest[batch.source_id] = (times, [batch.run_id])
        elif times == previous[0]:
            previous[1].append(batch.run_id)
    shared = sorted(source_id for source_id, (_, run_ids) in latest.items() if len(run_ids) > 1)
    if shared:
        raise ValueError(f"the newest archived imports of {shared[0]} share their capture times")
    return {source_id: run_ids[0] for source_id, (_, run_ids) in latest.items()}
