"""Enforce capture retention and refresh affected SQL projections."""

from datetime import UTC, datetime
from functools import partial
from pathlib import Path

from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.archive.files import read_small
from kn.archive.model import MAX_MANIFEST, ArchiveError, decode
from kn.archive.rules import RetentionPolicy
from kn.archive.sweep import enforce, selected
from kn.engine.claim_withdrawals import preserve, project, withdraw
from kn.engine.kept_copies import load_kept_copies
from kn.engine.packages.withdrawals import withdraw_packages
from kn.engine.profile import deployed_contracts
from kn.engine.unknown_claims import require_loaded, require_receipts
from kn.identity.journal import Journal
from kn.identity.store import lock as identity_lock
from kn.instants import read, utc
from kn.review.facts import refresh
from kn.review.store import lock as review_lock


def enforce_retention(
    connection: Connection,
    archive: Archive,
    data_dir: Path,
    at: datetime,
    policy: RetentionPolicy | None,
) -> dict[str, object]:
    # Lock in rebuild/ingestion order, so no engine load can slip between the selection and SQL.
    journal = Journal(data_dir)
    identity_lock(connection)
    review_lock(connection)
    state = journal.state()
    require_loaded(connection, archive, state, partial(selected, archive.root, at, policy))
    keep = partial(preserve, connection, archive)
    withdrawn = enforce(archive.root, at, policy, keep, datetime.now(UTC))
    changes = withdraw(connection, archive, state)
    contracts = deployed_contracts()
    if changes.places:
        refresh(
            connection,
            journal,
            contracts,
            touched=changes.places,
            records=changes.records,
            replace_history=True,
        )
    packages = withdraw_packages(connection, data_dir, archive, contracts)
    copies = load_kept_copies(connection, data_dir, archive, contracts)
    return {
        "status": "retention_enforced",
        "withdrawn": withdrawn,
        "claims_updated": changes.claims,
        "datasets_updated": packages.datasets,
        "review_items_deleted": packages.review_items,
        "copies_loaded": copies.loaded,
        "sources_unread": list(copies.unread),
    }


def read_policy(path: Path | None, cutoff: str | None) -> tuple[datetime, RetentionPolicy | None]:
    try:
        at = datetime.now(UTC) if cutoff is None else utc(read(cutoff))
    except ValueError:
        raise ArchiveError("withdrawal_input") from None
    policy = (
        None
        if path is None
        else decode(RetentionPolicy, read_small(path, MAX_MANIFEST), "retention_policy")
    )
    return at, policy


def restore_claim_status(connection: Connection, data_dir: Path) -> None:
    """Replay the identities and places of withdrawn claims before any retained input needs its predecessors."""
    try:
        archive = Archive.configured(use_index=False)
    except ArchiveError as error:
        if error.code != "archive_root_required":
            raise
        return
    if archive.root.exists():
        project(connection, archive)
        require_receipts(connection, archive, Journal(data_dir).state())
