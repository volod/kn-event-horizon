"""The runs that archived a batch of a source before its first load.

The identity journal knows a source only after a load that stated a record. Until then a batch whose load
failed looks like one of an archive that came without its journal, and a rebuild loads such an archive as
a whole. So each run of a source that the journal does not know is named before it archives anything, in
one small file for each source beside that journal. A rebuild leaves out what a named run archived.

The file is no part of the archive: a copy of the archive alone has no history, and all of it is loaded.
"""

import logging
import os
from pathlib import Path

from sqlalchemy.engine import Connection

from kn.archive.files import open_regular, publish, synced_write
from kn.archive.model import ArchiveError, Document, Segment, VersionOne, decode, encode
from kn.engine.attempts import Attempt
from kn.engine.outcomes import RunFailure
from kn.identity.journal import Journal
from kn.identity.store import knows_source

FIRST_RUNS_DIRECTORY = "first-runs"
_PRIVATE_DIRECTORY = 0o700
_PRIVATE_FILE = 0o600
_LOG = logging.getLogger(__name__)


class FirstRuns(Document):
    version: VersionOne = 1
    runs: tuple[Segment, ...]


def first_runs_path(data_dir: Path, source_id: str) -> Path:
    return Journal(data_dir).path.parent / FIRST_RUNS_DIRECTORY / f"{source_id}.json"


def first_runs(data_dir: Path, source_id: str) -> frozenset[str]:
    """The named runs of a source, which are the archive runs of what they archived."""
    path = first_runs_path(data_dir, source_id)
    if any(part.is_symlink() for part in (path, path.parent)):
        raise ArchiveError("archive_symlink")
    if not path.exists():
        return frozenset()
    with open_regular(path) as stream:
        return frozenset(decode(FirstRuns, stream.read(), "first_runs").runs)


def name_first_run(connection: Connection, data_dir: Path, attempt: Attempt) -> None:
    """Called under the source lock before a run archives, while no load has stated a record.

    A replay archives nothing.
    """
    source_id = attempt.stream.source_id
    if attempt.mode == "replay":
        return
    with connection.begin():
        if knows_source(connection, source_id):
            return
    try:
        known = first_runs(data_dir, source_id)
        if attempt.run_id not in known:
            _write(data_dir, source_id, known | {attempt.run_id})
    except (ArchiveError, OSError) as error:
        _LOG.error("the first runs of %s cannot be kept: %s", source_id, error)
        raise RunFailure("integrity_lost") from None


def _write(data_dir: Path, source_id: str, runs: frozenset[str]) -> None:
    path = first_runs_path(data_dir, source_id)
    for directory in (path.parent.parent, path.parent):
        directory.mkdir(parents=True, exist_ok=True, mode=_PRIVATE_DIRECTORY)
    pending = path.with_suffix(".partial")
    # An interrupted run can have left one.
    pending.unlink(missing_ok=True)
    synced_write(pending, encode(FirstRuns(runs=tuple(sorted(runs)))))
    os.chmod(pending, _PRIVATE_FILE)
    publish(pending, path, data_dir)
