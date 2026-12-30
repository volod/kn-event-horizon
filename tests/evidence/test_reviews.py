"""A review item about proposals names the capture that proposed them."""

from datetime import UTC, datetime

import pydantic
import pytest

from kn.evidence.reviews import ReviewItem
from tests.sample_keys import archive_id, sample_key


def _item(kind: str, capture: str | None = None) -> ReviewItem:
    return ReviewItem(
        kind="relation_candidate",
        candidates=(sample_key(kind, 1),),
        reason_code="reported_relation",
        opened_by="engine:fixture",
        opened_at=datetime(2026, 1, 1, tzinfo=UTC),
        archive_record_id=capture,
    )


def test_a_proposal_without_its_capture_is_refused() -> None:
    with pytest.raises(pydantic.ValidationError, match="names its capture"):
        _item("bookproposal")
    capture = archive_id("blob:1")
    named = _item("bookproposal", capture)
    assert named.row()["archive_record_id"] == capture
    assert _item("claim").row()["archive_record_id"] is None
