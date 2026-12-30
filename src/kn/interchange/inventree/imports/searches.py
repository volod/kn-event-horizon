"""Which resources an update cursor has to leave to a complete listing, and when that search ends.

After a withdrawal no kept capture states some objects, and a cursor shows only what changed. One
complete listing finds each of them that the instance still has, and the import loads it. The others are
gone, so the captures that stated them last are kept in a file under DATA_DIR. An object that comes back
gets a new capture. Without the file each resource is listed once more.
"""

import json
import logging
from collections import defaultdict
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.identity.journal import Journal
from kn.interchange.inventree.imports.fingerprint import last_changes
from kn.interchange.inventree.imports.gaps import METADATA_PART
from kn.interchange.inventree.imports.recapture import Recapture, last_captures, recapture
from kn.interchange.inventree.imports.source import InstanceSource
from kn.interchange.sync.model import EXCHANGE

SEARCHES_NAME = "ended-searches.json"
_LOG = logging.getLogger(__name__)

# The captures whose missing objects a complete listing did not show, by resource.
type Ended = Mapping[str, frozenset[str]]


@dataclass(frozen=True, slots=True)
class Search:
    """The records that a run looks for: their last captures by resource and record key."""

    wanted: Mapping[str, Mapping[str, str]]

    @classmethod
    def of(cls, found: Recapture) -> "Search":
        wanted: dict[str, dict[str, str]] = defaultdict(dict)
        for key in found.needed:
            # No listing returns the metadata of an object. It is read in its turn.
            if not key.endswith(METADATA_PART):
                wanted[key.partition(":")[0]][key] = found.captures[key]
        return cls(wanted)

    def resources(self, ended: Ended) -> frozenset[str]:
        """The resources to list in full."""
        return frozenset(
            resource
            for resource, records in self.wanted.items()
            if not ended.get(resource, frozenset()).issuperset(records.values())
        )

    def end(self, ended: Ended, complete: Collection[str], last: Mapping[str, str]) -> Ended:
        """What stays missing after a run that listed these resources completely.

        `last` has the last capture of each record after the run.
        """
        shown = {
            resource: frozenset(
                capture
                for key, capture in self.wanted.get(resource, {}).items()
                if last.get(key) == capture
            )
            for resource in complete
        }
        return {resource: found for resource, found in {**ended, **shown}.items() if found}


def start_search(
    connection: Connection, data_dir: Path, archive: Archive, source: InstanceSource
) -> Search | None:
    """What an update cursor cannot find again. A source without one always lists everything."""
    if source.overlap is None:
        return None
    state = Journal(data_dir).state()
    return Search.of(recapture(connection, archive, state, source.stream.source_id))


def cursor_starts(
    data_dir: Path, source: InstanceSource, unsettled: frozenset[str], search: Search | None
) -> dict[str, datetime]:
    """Where the update cursors start. A resource without an entry is listed in full.

    So is one with an object that waits, because that can load without a change that a cursor would
    show, and one with an object whose captures were withdrawn, until a complete listing lacks it.
    """
    if source.overlap is None or search is None:
        return {}
    state, resources = Journal(data_dir).state(), source.adapter.resources
    found = last_changes(state, source.stream.source_id, resources, source.overlap)
    again = search.resources(read_ended(data_dir, source.instance_id))
    return {resource: at for resource, at in found.items() if resource not in unsettled | again}


def end_search(
    data_dir: Path, source: InstanceSource, search: Search, complete: frozenset[str]
) -> None:
    """Remember what the complete listings of a run did not show.

    Called after a run that ended, so a failed run ends no search.
    """
    records = last_captures(Journal(data_dir).state(), source.stream.source_id)
    before = read_ended(data_dir, source.instance_id)
    ended = search.end(before, complete, {record.key: at for record, at in records.items()})
    if ended != before:
        keep_ended(data_dir, source.instance_id, ended)


def read_ended(data_dir: Path, instance_id: str) -> Ended:
    try:
        document = json.loads(_path(data_dir, instance_id).read_text(encoding="ascii"))
        return {str(name): frozenset(map(str, found)) for name, found in document.items()}
    except FileNotFoundError:
        return {}
    except (ValueError, TypeError, AttributeError):
        _LOG.warning("the ended searches of %s are unreadable; they start again", instance_id)
        return {}


def keep_ended(data_dir: Path, instance_id: str, ended: Ended) -> None:
    path = _path(data_dir, instance_id)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    partial = path.with_suffix(".partial")
    document = {name: sorted(found) for name, found in sorted(ended.items())}
    partial.write_text(json.dumps(document) + "\n", encoding="ascii")
    partial.chmod(0o600)
    partial.replace(path)


def _path(data_dir: Path, instance_id: str) -> Path:
    return data_dir / EXCHANGE / instance_id / SEARCHES_NAME
