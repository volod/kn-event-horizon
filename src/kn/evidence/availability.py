"""Claim identifiers remain referable after their evidence has been withdrawn."""

from datetime import datetime
from typing import Any, ClassVar, Self

from pydantic import model_validator

from kn.archive.model import RecordID
from kn.evidence.model import Claim
from kn.evidence.records import Record
from kn.evidence.vocabulary import ClaimAvailability
from kn.keys.registry import Digest
from kn.keys.typed import ClaimKey, RecordKey, SetItemKey
from kn.review.model import Instant, Text

TOMBSTONED = "evidence_tombstoned"


class ClaimEvidenceStatus(Record):
    TABLE: ClassVar[str] = "claim_evidence_status"
    KEY: ClassVar[str] = "claim_key"
    MUTABLE: ClassVar[frozenset[str]] = frozenset({"archive_record_id", "status", "tombstoned_at"})

    claim_key: ClaimKey
    record_id: RecordKey
    source_version_id: Digest
    # A version can hold several claims of a field: a late one makes it state its reading again.
    change_set_id: Digest | None
    field_id: Text
    source_item_key: SetItemKey | None
    archive_record_id: RecordID | None = None
    tombstoned_at: Instant | None = None
    status: ClaimAvailability = "available"

    @model_validator(mode="after")
    def _withdrawal(self) -> Self:
        withdrawn = self.status == TOMBSTONED
        if withdrawn != (self.archive_record_id is not None) or withdrawn != (
            self.tombstoned_at is not None
        ):
            raise ValueError("withdrawn claim evidence requires a capture and a withdrawal time")
        return self

    @classmethod
    def available(cls, claim: Claim) -> Self:
        return cls(
            claim_key=claim.key,
            record_id=claim.record_id,
            source_version_id=claim.source_version_id,
            change_set_id=claim.change_set_id,
            field_id=claim.field_id,
            source_item_key=claim.source_item_key,
        )

    def _key(self, columns: dict[str, Any]) -> str:
        return self.claim_key

    def withdraw(self, archive_id: str, at: datetime) -> Self:
        return type(self).model_validate(
            {
                **self.model_dump(),
                "archive_record_id": archive_id,
                "tombstoned_at": at,
                "status": TOMBSTONED,
            }
        )

    def columns(self) -> dict[str, Any]:
        return self.model_dump(exclude={self.KEY})
