"""Empty statements that arrived before the value they empty.

A package can empty an observation field that this instance has not seen. An earlier package may
still bring its value, so the import journals the statement under a record of its own
(`waiting_record`). When an older value arrives, the packages that wait for it are read again from
the archive, and only their waiting fields are loaded, as if they had arrived in order.
"""

import io
import logging
from collections.abc import Iterator

from kn.archive import Archive
from kn.archive.model import ArchiveError
from kn.engine.mapping.model import MappedRecord
from kn.identity.model import SourceKey, Version
from kn.identity.profiles import Profile
from kn.identity.state import State
from kn.identity.tracking.changes import current
from kn.interchange.import_identity import awaited_record, inactive_ids, waiting_record
from kn.interchange.import_known import at_import
from kn.interchange.import_load import Groups, Planned, in_load_order, plan_import
from kn.interchange.import_model import OpenedPackage
from kn.interchange.import_producer import own_import
from kn.interchange.import_read import open_capture
from kn.interchange.model import InterchangeContract

_LOG = logging.getLogger(__name__)
# The archive no longer gives these packages, so their statements are gone with them.
_WITHDRAWN = frozenset({"capture_tombstoned", "capture_not_found"})


def due(
    state: State,
    loaded: Planned,
    contract: InterchangeContract,
    profiles: dict[str, Profile],
    *,
    package_producer: str,
    same: bool,
    incoming_id: str,
    incoming: OpenedPackage,
) -> Groups:
    """The waiting fields that are later than the values just loaded, in the order of their times."""
    found: list[tuple[Profile, MappedRecord]] = []
    for (record_id, fetch_id), wanted in _captures(state, loaded).items():
        # The same package can bring a value and its later empty statement. During
        # preview its capture does not exist yet.
        own = same
        opened: OpenedPackage | None = incoming
        if record_id != incoming_id:
            opened, code = _opened(record_id, contract)
            if opened is not None:
                # Each statement keeps the rights of its own import.
                own = own_import(code, state, opened, record_id, same)
        if opened is None:
            continue
        planned = plan_import(
            opened,
            contract,
            profiles,
            package_producer=package_producer,
            same_producer=own,
            record_id=record_id,
            fetch_id=fetch_id,
            inactive=inactive_ids(state, opened.records, package_producer, same=own),
            known=at_import(state).known,
            waits=lambda *_: False,
        )
        found.extend(
            (profile, row)
            for profile, rows in planned.others
            for row in rows
            if row.delivery.record in wanted and row.delivery.statements[0].value is None
        )
    return in_load_order(found)


def _captures(state: State, loaded: Planned) -> dict[tuple[str, str], set[SourceKey]]:
    """The fields to fetch from each package after this load."""
    captures: dict[tuple[str, str], set[SourceKey]] = {}
    for _, rows in loaded.others:
        for row in rows:
            # A replay can record a waiting statement after the value that it is later than.
            record = awaited_record(row.delivery.record)
            for version in _later(state, record):
                key = (version.archive_record_id, version.fetch_id)
                captures.setdefault(key, set()).add(record)
    return captures


def _later(state: State, record: SourceKey) -> Iterator[Version]:
    """Waiting versions of a field that are later than its current version."""
    waiting = state.record_versions.get(waiting_record(record).record_id, ())
    head = current(state, record, "fetch") if waiting else None
    if head is None:
        return
    for key in waiting:
        if state.versions[key].observed_at > state.versions[head].observed_at:
            yield state.versions[key]


def _opened(record_id: str, contract: InterchangeContract) -> tuple[OpenedPackage | None, str]:
    """Read an earlier package under the import rule that its capture names, and give that rule."""
    buffer = io.BytesIO()
    try:
        metadata = Archive.configured().replay(record_id, buffer)
    except ArchiveError as error:
        if error.code not in _WITHDRAWN:
            raise
        _LOG.warning("a withdrawn package no longer empties fields: %s", record_id)
        return None, ""
    return open_capture(buffer.getvalue(), contract, metadata.code_sha256), metadata.code_sha256
