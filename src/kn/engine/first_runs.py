"""The runs of a source about which the identity journal says too little for a rebuild.

The identity journal knows a source only after a load that stated a record. Until then a batch whose load
failed looks like one of an archive that came without its journal, and a rebuild loads such an archive as
a whole. So each run of a source that the journal does not know is named before it archives anything, in
one small file for each source beside that journal. A rebuild leaves out what a named run archived.

A page without a valid record states nothing in the journal, also when it was loaded. So the file also names
each run that loaded such a silent page, and a rebuild leaves out one that it does not name. Each name has
the length of the journal at its load, because neither the journal nor a capture time gives its place.

While a rebuild loads an archive without a history, the file also names the runs of that archive
(`kn.engine.whole_archive`). When the rebuild stops, they tell the next one to load all of them.

The file is no part of the archive: a copy of the archive alone has no history, and all of it is loaded.
"""

import logging
import os
from collections.abc import Collection
from pathlib import Path

from pydantic import NonNegativeInt
from sqlalchemy.engine import Connection

from kn.archive.files import open_regular, publish, synced_write
from kn.archive.model import ArchiveError, BatchKey, Document, Segment, VersionOne, decode, encode
from kn.engine.attempts import Attempt
from kn.engine.outcomes import RunFailure
from kn.identity.journal import Journal
from kn.identity.store import knows_source
from kn.sources.config.schema import CrawlerConfigError

FIRST_RUNS_DIRECTORY = "first-runs"
_PRIVATE_DIRECTORY = 0o700
_PRIVATE_FILE = 0o600
_LOG = logging.getLogger(__name__)


class SilentLoad(Document):
    run: Segment
    # The last journal position before the load.
    after: NonNegativeInt


class FirstRuns(Document):
    version: VersionOne = 1
    # Archived something while the journal did not know the source.
    runs: tuple[Segment, ...] = ()
    # Loaded a page without a valid record, in the order of the loads.
    silent: tuple[SilentLoad, ...] = ()
    # Came with the archive, and no rebuild has loaded all of them yet.
    rebuilding: tuple[Segment, ...] = ()

    def names_silent(self, run_id: str) -> bool:
        return any(item.run == run_id for item in self.silent)


def first_runs_path(data_dir: Path, source_id: str) -> Path:
    return Journal(data_dir).path.parent / FIRST_RUNS_DIRECTORY / f"{source_id}.json"


def first_runs(data_dir: Path, source_id: str) -> FirstRuns:
    """The named runs of a source, which are the archive runs of what they archived."""
    path = first_runs_path(data_dir, source_id)
    if any(part.is_symlink() for part in (path, path.parent)):
        raise ArchiveError("archive_symlink")
    if not path.exists():
        return FirstRuns()
    with open_regular(path) as stream:
        return decode(FirstRuns, stream.read(), "first_runs")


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
        if attempt.run_id not in known.runs:
            runs = tuple(sorted({*known.runs, attempt.run_id}))
            _write(data_dir, source_id, known.model_copy(update={"runs": runs}))
    except (ArchiveError, OSError) as error:
        _LOG.error("the first runs of %s cannot be kept: %s", source_id, error)
        raise RunFailure("integrity_lost") from None


def require_loaded_archive(data_dir: Path, source_id: str) -> None:
    """Refuse a run or a replay of a source after a rebuild that stopped before it loaded all of its pages.

    The journal would put the new page before the older ones. Called under the source lock, which keeps
    a rebuild out, and before the attempt is registered.
    """
    if first_runs(data_dir, source_id).rebuilding:
        raise CrawlerConfigError(
            ("identity", "source_id"),
            "stoppedRebuild",
            "the last rebuild stopped before it loaded every archived page; repeat it first",
        )


def name_rebuilding(data_dir: Path, source_id: str, runs: Collection[str]) -> None:
    """Name what a rebuild loads as a whole, or nothing once all of it was loaded."""
    known = first_runs(data_dir, source_id)
    rebuilding = tuple(sorted(runs))
    if rebuilding != known.rebuilding:
        _write(data_dir, source_id, known.model_copy(update={"rebuilding": rebuilding}))


def rebuilding_sources(data_dir: Path) -> list[str]:
    """The sources of which a rebuild has still to load a page."""
    directory = first_runs_path(data_dir, "").parent
    sources = sorted(path.stem for path in directory.glob("*.json"))
    return [source_id for source_id in sources if first_runs(data_dir, source_id).rebuilding]


def name_silent_load(data_dir: Path, batch: BatchKey, after: int) -> None:
    """Called as the last step before the commit of a load that stated nothing.

    When the process stops in between, the next run completes the load. A name keeps its first place,
    which a rebuild follows.
    """
    known = first_runs(data_dir, batch.source_id)
    if not known.names_silent(batch.run_id):
        silent = (*known.silent, SilentLoad(run=batch.run_id, after=after))
        _write(data_dir, batch.source_id, known.model_copy(update={"silent": silent}))


def _write(data_dir: Path, source_id: str, known: FirstRuns) -> None:
    path = first_runs_path(data_dir, source_id)
    for directory in (path.parent.parent, path.parent):
        directory.mkdir(parents=True, exist_ok=True, mode=_PRIVATE_DIRECTORY)
    pending = path.with_suffix(".partial")
    # An interrupted run can have left one.
    pending.unlink(missing_ok=True)
    synced_write(pending, encode(known))
    os.chmod(pending, _PRIVATE_FILE)
    publish(pending, path, data_dir)
