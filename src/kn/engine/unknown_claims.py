"""Refuse a withdrawal while the database does not know the claims that it takes.

The sweep copies the receipt of each claim from the database. A database that never loaded a capture,
such as an empty one or one whose load stopped, has nothing to copy. The place of the claims would then
be lost for good, and no later load of their record could follow them. The identity journal tells which
versions made claims.
"""

from collections.abc import Callable, Collection

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.archive.model import ArchiveError
from kn.engine.withdrawal_receipts import waiting_receipts
from kn.evidence.availability import ClaimEvidenceStatus
from kn.evidence.store import evidence_tables
from kn.identity.state import State
from kn.identity.tracking.claims import CLAIM_KINDS

NOT_LOADED = "claims_not_loaded"
RECEIPT_MISSING = "claim_withdrawal_missing"
# A load needs the claims that earlier captures of its records made.
EARLIER_MISSING = "earlier_claims_missing"


def require_loaded(
    connection: Connection, archive: Archive, state: State, selected: Callable[[], set[str]]
) -> None:
    """Refuse a sweep that needs a capture whose claims the database does not know.

    It needs the `selected` captures, which it withdraws, and the withdrawn ones, whose kept copies it
    loads. A run that completes the load, or a rebuild, gives the database the claims.
    """
    gone = {stone.record_id for stone in archive.tombstones()}
    versions = _unknown(connection, archive, state)
    if not versions:
        return
    captures = {state.versions[key].archive_record_id for key in versions}
    captures |= {
        seen.archive_record_id for seen in state.seen.values() if seen.version_id in versions
    }
    _refuse(captures & (gone | selected()), NOT_LOADED)


def require_receipts(connection: Connection, archive: Archive, state: State) -> None:
    """Refuse a rebuild without the receipts of a withdrawn version. Nothing else has its claims."""
    gone = {stone.record_id for stone in archive.tombstones()}
    versions = _unknown(connection, archive, state)
    _refuse({state.versions[key].archive_record_id for key in versions} & gone, RECEIPT_MISSING)


def _unknown(connection: Connection, archive: Archive, state: State) -> set[str]:
    """The journaled versions whose claims have neither a row nor a receipt that waits."""
    status = evidence_tables()[ClaimEvidenceStatus.TABLE]
    query = sa.select(status.c.source_version_id).distinct()
    known: set[str] = set(connection.scalars(query))
    unknown = {
        version
        for version, made in state.version_changes.items()
        if version not in known
        and any(item.change in CLAIM_KINDS for item in state.changes[made].changes)
    }
    if unknown:
        unknown -= {receipt.source_version_id for receipt in waiting_receipts(archive)}
    return unknown


def _refuse(captures: Collection[str], reason: str) -> None:
    if captures:
        raise ArchiveError(reason, capture=min(captures))
