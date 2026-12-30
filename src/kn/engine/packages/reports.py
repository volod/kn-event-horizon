"""The report that a package load writes beside its rows, in one directory for each capture.

The engine writes it, because a purge deletes the package with the name of its adapter. The place
follows from the batch of the capture alone, so a tombstone is enough to find it.
"""

import json
import shutil
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from kn.archive import Archive
from kn.archive.model import BatchKey
from kn.engine.packages.bundle import PACKAGE_BATCH

REPORT_DIRECTORY = "package-reports"
REPORT_FILE = "reconciliation.json"


def publish_report(data_dir: Path, batch: BatchKey, document: dict[str, Any]) -> Path:
    path = _directory(data_dir, batch) / REPORT_FILE
    payload = (json.dumps(document, ensure_ascii=True, indent=2, sort_keys=True) + "\n").encode()
    if path.is_file() and path.read_bytes() == payload:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as staged:
        temporary = Path(staged.name)
        try:
            staged.write(payload)
            staged.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
    return path


def remove_withdrawn_reports(data_dir: Path, archive: Archive) -> None:
    """Delete the reports of withdrawn captures, with what a stopped load left beside them."""
    for stone in archive.tombstones():
        if stone.batch.batch_id == PACKAGE_BATCH:
            directory = _directory(data_dir, stone.batch)
            if directory.exists():
                shutil.rmtree(directory)


def _directory(data_dir: Path, batch: BatchKey) -> Path:
    domain, source_id, run_id, _ = batch.parts()
    return data_dir / REPORT_DIRECTORY / domain / source_id.partition(":")[2] / run_id
