"""Which objects of an instance an import has to read again, although they did not change.

An update cursor lists only what changed, and an import whose lists did not change is not loaded. Both
rest on what KN holds. After a withdrawal nothing kept states an object any more, and a rule of the
retention policy can admit purged content again. The capture of the last observation tells both.
"""

from dataclasses import dataclass
from datetime import UTC, datetime

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.archive.catalog import is_withdrawn
from kn.archive.model import deletion_scope
from kn.archive.rules import read_rules
from kn.evidence.read import lookup
from kn.evidence.store import evidence_tables
from kn.evidence.withdrawn import WithdrawnClaim
from kn.identity.model import Seen, SourceKey, Version
from kn.identity.state import State


@dataclass(frozen=True, slots=True)
class Recapture:
    """Records of one source by the key that the instance gives them."""

    # No kept capture states them.
    lost: frozenset[str]
    # Purged content of theirs stays out.
    withheld: frozenset[str]
    # A rule admits what stayed out until now.
    readmitted: frozenset[str]

    @property
    def needed(self) -> frozenset[str]:
        return self.lost | self.readmitted

    def resources(self) -> frozenset[str]:
        return frozenset(key.partition(":")[0] for key in self.needed)


def recapture(connection: Connection, archive: Archive, state: State, source_id: str) -> Recapture:
    last = last_captures(state, source_id)
    gone = {item for item in set(last.values()) if is_withdrawn(archive.root, item, None)}
    withheld = _withheld(connection, {key: at for key, at in last.items() if at not in gone})
    admitted = read_rules(archive.root).readmits(deletion_scope(source_id), datetime.now(UTC))
    return Recapture(
        frozenset(record.key for record, capture in last.items() if capture in gone),
        withheld,
        withheld if admitted else frozenset(),
    )


def last_captures(state: State, source_id: str) -> dict[SourceKey, str]:
    """The capture of the last observation of each record, in journal order."""
    result: dict[SourceKey, str] = {}
    for event in state.events:
        item = event.payload
        if isinstance(item, Version):
            record = item.record
        elif isinstance(item, Seen):
            record = state.versions[item.version_id].record
        else:
            continue
        if record.source == source_id:
            result[record] = item.archive_record_id
    return result


def _withheld(connection: Connection, last: dict[SourceKey, str]) -> frozenset[str]:
    """The records whose last kept capture states a claim that stays out."""
    table: sa.Table = evidence_tables()[WithdrawnClaim.TABLE]
    stated = {(record.record_id, capture): record.key for record, capture in last.items()}
    rows = lookup(connection, table, table.c.archive_record_id, set(last.values()))
    found = ((row["record_id"], row["archive_record_id"]) for row in rows)
    return frozenset(stated[place] for place in found if place in stated)
