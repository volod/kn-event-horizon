"""Preserve claim identities before archive deletion and restore their status without payloads."""

from collections.abc import Iterable, Iterator
from itertools import batched
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.archive.catalog import is_withdrawn
from kn.archive.files import (
    check_directories,
    exclusive_lock,
    publish,
    read_small,
    reclaim_staging,
    staging,
    sync_publication,
    synced_write,
)
from kn.archive.model import (
    MAX_DESCRIPTOR,
    ArchiveError,
    Document,
    RecordID,
    VersionOne,
    decode,
    encode,
)
from kn.archive.sweep import CaptureIDs
from kn.evidence.availability import TOMBSTONED, ClaimEvidenceStatus
from kn.evidence.model import Claim
from kn.evidence.store import evidence_tables
from kn.keys.registry import Digest
from kn.keys.typed import ClaimKey, RecordKey, SetItemKey
from kn.review.model import Text

_DIRECTORY = "claim-withdrawals"
_STAGING = "_claim-withdrawals"
_LOOKUP_BATCH = 500


class ClaimWithdrawal(Document):
    version: VersionOne
    claim_key: ClaimKey
    archive_record_id: RecordID
    record_id: RecordKey
    source_version_id: Digest
    change_set_id: Digest | None
    field_id: Text
    source_item_key: SetItemKey | None

    def status(self) -> ClaimEvidenceStatus:
        return ClaimEvidenceStatus(**self.model_dump(exclude={"version", "archive_record_id"}))


def preserve(connection: Connection, archive: Archive, captures: tuple[CaptureIDs, ...]) -> None:
    """Journal only identifiers while the sweep holds the affected archive source lock."""
    root = archive.root
    with exclusive_lock(root / "locks" / _STAGING):
        reclaim_staging(root, _STAGING)
        for group in batched(captures, _LOOKUP_BATCH):
            for receipt in _matching(connection, group):
                _persist(root, receipt)


def _persist(root: Path, receipt: ClaimWithdrawal) -> None:
    directory = root / _DIRECTORY
    check_directories(root, directory)
    path = directory / (receipt.claim_key + ".json")
    if path.exists() or path.is_symlink():
        if _read(path) != receipt:
            raise ArchiveError("claim_withdrawal_capture")
        sync_publication(path, root)
        return
    with staging(root, _STAGING) as staged:
        pending = staged / path.name
        synced_write(pending, encode(receipt))
        publish(pending, path, root)


def _matching(
    connection: Connection, captures: tuple[CaptureIDs, ...]
) -> Iterator[ClaimWithdrawal]:
    by_record = dict(captures)
    by_fetch = {fetch: record for record, fetch in captures if fetch is not None}
    tables = evidence_tables()
    claim, evidence = tables["claims"], tables["evidence_records"]
    query = (
        sa.select(
            claim.c.claim_key,
            claim.c.record_id,
            claim.c.source_version_id,
            claim.c.change_set_id,
            claim.c.field_id,
            claim.c.source_item_key,
            evidence.c.archive_record_id,
            evidence.c.fetch_id,
        )
        .join(evidence, evidence.c.evidence_id == claim.c.evidence_id)
        .where(
            evidence.c.archive_record_id.in_(list(by_record))
            | (evidence.c.archive_record_id.is_(None) & evidence.c.fetch_id.in_(list(by_fetch)))
        )
    )
    for row in connection.execute(query).mappings():
        values = dict(row)
        fetch = values.pop("fetch_id")
        values["archive_record_id"] = values["archive_record_id"] or by_fetch[fetch]
        yield ClaimWithdrawal(version=1, **values)


def _read(path: Path) -> ClaimWithdrawal:
    if path.is_symlink() or not path.is_file():
        raise ArchiveError("claim_withdrawal_path")
    receipt = decode(ClaimWithdrawal, read_small(path, MAX_DESCRIPTOR), "claim_withdrawal_schema")
    if path.name != receipt.claim_key + ".json":
        raise ArchiveError("claim_withdrawal_path")
    return receipt


def withdraw_cited(connection: Connection, archive: Archive, claims: Iterable[Claim]) -> None:
    """Withdraw new claims that cite a capture which an earlier sweep has already withdrawn.

    A newer version empties a value that arrives late, and its own page can be gone by then.
    """
    cited = {(claim.evidence.archive_record_id, claim.evidence.fetch_id) for claim in claims}
    gone = [(key, fetch) for key, fetch in cited if key and is_withdrawn(archive.root, key, None)]
    if gone:
        preserve(connection, archive, tuple(sorted(gone)))
        project(connection, archive)


def _statuses(archive: Archive) -> Iterator[ClaimEvidenceStatus]:
    directory = archive.root / _DIRECTORY
    check_directories(archive.root, directory)
    if not directory.exists():
        return
    if not directory.is_dir():
        raise ArchiveError("claim_withdrawal_path")
    stones = {stone.record_id: stone for stone in archive.tombstones()}
    for path in sorted(directory.iterdir()):
        receipt = _read(path)
        # A receipt can precede an interrupted withdrawal. Only a tombstone activates it.
        stone = stones.get(receipt.archive_record_id)
        if stone is not None:
            yield receipt.status().withdraw(stone.record_id, stone.withdrawn_at)


def project(connection: Connection, archive: Archive) -> set[str]:
    """Restore the status projection idempotently. Return new or newly withdrawn claim keys."""
    status = evidence_tables()[ClaimEvidenceStatus.TABLE]
    changed: set[str] = set()
    for receipts in batched(_statuses(archive), _LOOKUP_BATCH):
        statement = insert(status).values([item.row() for item in receipts])
        query = statement.on_conflict_do_update(
            index_elements=[status.c.claim_key],
            set_={name: statement.excluded[name] for name in ClaimEvidenceStatus.MUTABLE},
            where=status.c.status != TOMBSTONED,
        ).returning(status.c.claim_key)
        changed.update(connection.scalars(query))
    return changed
