"""Which archived packages a run loaded.

A package states nothing in the identity journal, and the archive keeps it before its load, so neither
tells whether the database ever held it. One small file for each source in the archive root names the
runs whose package was loaded. A rebuild loads those and leaves out a package whose load failed. The
file is written before the load commits: a run that stops in between completes the same package.
"""

from collections.abc import Collection, Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy.exc import DataError, IntegrityError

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
    MAX_MANIFEST,
    ArchiveError,
    BatchKey,
    Document,
    Segment,
    VersionOne,
    decode,
    encode,
)

LOADED_DIRECTORY = "loaded-packages"


class LoadedPackages(Document):
    version: VersionOne = 1
    runs: tuple[Segment, ...]


def loaded_path(root: Path, source_id: str) -> Path:
    domain = source_id.partition(":")[0]
    return root / LOADED_DIRECTORY / domain / f"{source_id}.json"


def loaded_runs(root: Path, source_id: str) -> frozenset[str] | None:
    """The archive runs whose package was loaded. None when the source has no history here."""
    path = loaded_path(root, source_id)
    if path.is_symlink():
        raise ArchiveError("archive_symlink")
    if not path.exists():
        return None
    return frozenset(decode(LoadedPackages, read_small(path, MAX_MANIFEST), "loaded_packages").runs)


def was_loaded(root: Path, batch: BatchKey) -> bool:
    """Whether a rebuild loads this package. Without any history of its source it does."""
    runs = loaded_runs(root, batch.source_id)
    return runs is None or batch.run_id in runs


def name_loaded(root: Path, source_id: str, batches: Collection[BatchKey]) -> None:
    """Add what the database holds. This starts the history of a source, also with no package."""
    with source_lock(root, source_id.partition(":")[0], source_id):
        known = loaded_runs(root, source_id)
        runs = (known or frozenset()) | {batch.run_id for batch in batches}
        if runs != known:
            _write(root, source_id, runs)


@contextmanager
def refused_commit(root: Path, batch: BatchKey) -> Iterator[None]:
    """Take the name back when the database refuses the commit of the load that wrote it.

    An earlier load of the package keeps its name. Any other error leaves the name: the commit can have
    succeeded, and otherwise the interrupted run loads the package when it resumes.
    """
    source_id = batch.source_id
    before = loaded_runs(root, source_id) or frozenset()
    try:
        yield
    except (DataError, IntegrityError):
        with source_lock(root, batch.domain, source_id):
            runs = loaded_runs(root, source_id) or frozenset()
            if batch.run_id in runs - before:
                _write(root, source_id, runs - {batch.run_id})
        raise


def _write(root: Path, source_id: str, runs: Collection[str]) -> None:
    path = loaded_path(root, source_id)
    scope = source_staging(source_id.partition(":")[0], source_id)
    reclaim_staging(root, *scope)
    with staging(root, *scope) as staged:
        pending = staged / path.name
        synced_write(pending, encode(LoadedPackages(runs=tuple(sorted(runs)))))
        publish(pending, path, root)
