"""Enforce capture retention and refresh affected SQL projections."""

from datetime import UTC, datetime
from functools import partial
from itertools import batched
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.archive.files import read_small
from kn.archive.model import MAX_MANIFEST, ArchiveError, decode
from kn.archive.sweep import RetentionPolicy
from kn.engine.claim_withdrawals import preserve, project
from kn.engine.profile import deployed_contracts
from kn.evidence.store import evidence_tables
from kn.identity.journal import Journal
from kn.identity.store import lock as identity_lock
from kn.review.facts import refresh
from kn.review.store import lock as review_lock

_LOOKUP_BATCH = 500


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
    changed = project(connection, archive)
    if changed:
        refresh(connection, journal, deployed_contracts(), touched=_subjects(connection, changed))
    return {"status": "retention_enforced", "withdrawn": withdrawn, "claims_updated": len(changed)}


def _subjects(connection: Connection, keys: set[str]) -> set[tuple[str, str]]:
    claims = evidence_tables()["claims"]
    result: set[tuple[str, str]] = set()
    for group in batched(sorted(keys), _LOOKUP_BATCH):
        query = sa.select(claims.c.kn_id, claims.c.field_id).where(claims.c.claim_key.in_(group))
        result.update((row.kn_id, row.field_id) for row in connection.execute(query))
    return result


def read_policy(path: Path | None, cutoff: str | None) -> tuple[datetime, RetentionPolicy]:
    try:
        at = datetime.now(UTC) if cutoff is None else datetime.fromisoformat(cutoff)
    except ValueError:
        raise ArchiveError("withdrawal_input") from None
    if at.utcoffset() is None:
        raise ArchiveError("withdrawal_input")
    policy = (
        RetentionPolicy()
        if path is None
        else decode(RetentionPolicy, read_small(path, MAX_MANIFEST), "retention_policy")
    )
    return at.astimezone(UTC), policy


def restore_claim_status(connection: Connection) -> None:
    """Replay durable claim statuses before any retained input needs its predecessors."""
    try:
        archive = Archive.configured(use_index=False)
    except ArchiveError as error:
        if error.code != "archive_root_required":
            raise
        return
    if archive.root.exists():
        project(connection, archive)
