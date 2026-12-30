"""The receipts by which a withdrawn claim keeps its identity and place without its content."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Self

from kn.archive import Archive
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
    Moment,
    RecordID,
    VersionOne,
    decode,
    encode,
)
from kn.evidence.availability import ClaimEvidenceStatus
from kn.evidence.model import Claim
from kn.evidence.vocabulary import AssertionType, EvidenceClass, RevisionKind
from kn.evidence.withdrawn import WithdrawnClaim
from kn.identity.model import KnId
from kn.keys.registry import Digest
from kn.keys.typed import ClaimKey, RecordKey, SetItemKey
from kn.review.model import Text

_DIRECTORY = "claim-withdrawals"
_STAGING = "_claim-withdrawals"
EMPTIED = "emptied"


class ClaimWithdrawal(Document):
    version: VersionOne
    claim_key: ClaimKey
    archive_record_id: RecordID
    kn_id: KnId
    record_id: RecordKey
    source_version_id: Digest
    change_set_id: Digest | None
    field_id: Text
    source_item_key: SetItemKey | None
    supersedes: ClaimKey | None
    precedes: ClaimKey | None
    renews: ClaimKey | None
    revision_kind: RevisionKind | None
    valid_from: Moment | None
    assertion_type: AssertionType
    evidence_class: EvidenceClass
    conditional: bool
    recorded_at: Moment
    # When a load left the claim out, because its content had been purged. Its capture is kept.
    withheld_at: Moment | None = None

    @classmethod
    def of(
        cls, claim: Claim, archive_record_id: str, *, withheld_at: datetime | None = None
    ) -> Self:
        """The receipt of a claim that a load does not write."""
        copied = ClaimEvidenceStatus.available(claim).model_dump(
            exclude={*ClaimEvidenceStatus.MUTABLE}
        )
        return cls(
            version=1,
            **copied,
            archive_record_id=archive_record_id,
            kn_id=claim.kn_id,
            supersedes=claim.supersedes,
            precedes=claim.precedes,
            renews=claim.renews,
            revision_kind=claim.revision_kind,
            valid_from=claim.starts_at,
            assertion_type=claim.assertion_type,
            evidence_class=claim.evidence_class,
            conditional=claim.change_kind == EMPTIED or bool(claim.conditions),
            recorded_at=claim.recorded_at,
            withheld_at=withheld_at,
        )

    def status(self, withdrawn_at: datetime) -> ClaimEvidenceStatus:
        names = ClaimEvidenceStatus.model_fields.keys() - {"archive_record_id"}
        available = ClaimEvidenceStatus(**self.model_dump(include=names))
        return available.withdraw(self.archive_record_id, withdrawn_at)

    def place(self, withdrawn_at: datetime) -> WithdrawnClaim:
        content = self.model_dump(include=set(WithdrawnClaim.model_fields))
        return WithdrawnClaim(**content, withdrawn_at=withdrawn_at)


@contextmanager
def receipts_lock(root: Path) -> Iterator[None]:
    with exclusive_lock(root / "locks" / _STAGING):
        reclaim_staging(root, _STAGING)
        yield


def persist(root: Path, receipt: ClaimWithdrawal) -> None:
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


def _read(path: Path) -> ClaimWithdrawal:
    if path.is_symlink() or not path.is_file():
        raise ArchiveError("claim_withdrawal_path")
    receipt = decode(ClaimWithdrawal, read_small(path, MAX_DESCRIPTOR), "claim_withdrawal_schema")
    if path.name != receipt.claim_key + ".json":
        raise ArchiveError("claim_withdrawal_path")
    return receipt


def _stored(archive: Archive) -> Iterator[ClaimWithdrawal]:
    directory = archive.root / _DIRECTORY
    check_directories(archive.root, directory)
    if not directory.exists():
        return
    if not directory.is_dir():
        raise ArchiveError("claim_withdrawal_path")
    yield from map(_read, sorted(directory.iterdir()))


def receipts(archive: Archive) -> Iterator[tuple[ClaimWithdrawal, datetime]]:
    """The receipts of withdrawn captures and withheld claims, each with the time that it ended."""
    stones = {stone.record_id: stone for stone in archive.tombstones()}
    for receipt in _stored(archive):
        if receipt.withheld_at is not None:
            yield receipt, receipt.withheld_at
            continue
        # A receipt can precede an interrupted withdrawal. Only a tombstone activates it.
        stone = stones.get(receipt.archive_record_id)
        if stone is not None:
            yield receipt, stone.withdrawn_at


def waiting_receipts(archive: Archive) -> Iterator[ClaimWithdrawal]:
    """The receipts whose capture has no tombstone yet, because a sweep stopped before it."""
    stones = {stone.record_id for stone in archive.tombstones()}
    for receipt in _stored(archive):
        if receipt.withheld_at is None and receipt.archive_record_id not in stones:
            yield receipt
