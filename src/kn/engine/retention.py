"""Enforce capture retention and refresh affected SQL projections."""

from datetime import UTC, datetime
from functools import partial
from pathlib import Path

from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.archive.files import read_small
from kn.archive.model import MAX_MANIFEST, ArchiveError, decode
from kn.archive.sweep import RetentionPolicy
from kn.engine.claim_withdrawals import preserve, project, withdraw
from kn.engine.profile import deployed_contracts
from kn.identity.journal import Journal
from kn.identity.store import lock as identity_lock
from kn.instants import read, utc
from kn.review.facts import refresh
from kn.review.store import lock as review_lock


def enforce_retention(
    connection: Connection,
    archive: Archive,
    journal: Journal,
    at: datetime,
    policy: RetentionPolicy,
) -> dict[str, object]:
    # Lock in rebuild/ingestion order, so no engine load can slip between the selection and SQL.
    identity_lock(connection)
    review_lock(connection)
    withdrawn = archive.enforce_retention(
        at,
        policy,
        before_withdrawal=partial(preserve, connection, archive),
        withdrawn_at=datetime.now(UTC),
    )
    changed, touched = withdraw(connection, archive)
    if touched:
        contracts = deployed_contracts()
        refresh(connection, journal, contracts, touched=touched, replace_history=True)
    return {"status": "retention_enforced", "withdrawn": withdrawn, "claims_updated": changed}


def read_policy(path: Path | None, cutoff: str | None) -> tuple[datetime, RetentionPolicy]:
    try:
        at = datetime.now(UTC) if cutoff is None else utc(read(cutoff))
    except ValueError:
        raise ArchiveError("withdrawal_input") from None
    policy = (
        RetentionPolicy()
        if path is None
        else decode(RetentionPolicy, read_small(path, MAX_MANIFEST), "retention_policy")
    )
    return at, policy


def restore_claim_status(connection: Connection) -> None:
    """Replay the identities and places of withdrawn claims before any retained input needs its predecessors."""
    try:
        archive = Archive.configured(use_index=False)
    except ArchiveError as error:
        if error.code != "archive_root_required":
            raise
        return
    if archive.root.exists():
        project(connection, archive)
