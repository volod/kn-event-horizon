"""An instant whose UTC value is outside the calendar is a validation error."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from kn.contracts.model import canonical
from kn.evidence.records import Time
from kn.identity.calibration.samples import load_samples
from kn.identity.lifecycle_reviews import ReviewDetails
from kn.instants import utc
from kn.review.model import KeyPart
from tests.identity.calibration_fixtures import organization_pair
from tests.instants import LIMITS, OUTSIDE
from tests.review.test_protocol import request

FIRST = datetime.min.replace(tzinfo=UTC)
LAST = datetime.max.replace(tzinfo=UTC)
REFUSED = "outside the calendar"


@pytest.mark.parametrize("value", OUTSIDE)
def test_an_instant_outside_the_calendar_is_a_validation_error(value: str) -> None:
    details = {"request_id": "1", "reason": "Fixture", "evidence": "e:1"}
    with pytest.raises(ValidationError, match=REFUSED):
        request(performed_at=value)
    with pytest.raises(ValidationError, match=REFUSED):
        ReviewDetails.model_validate({**details, "performed_at": value})
    with pytest.raises(ValidationError, match=REFUSED):
        Time.model_validate({"at": value, "precision": "second"})
    with pytest.raises(ValidationError, match=REFUSED):
        Time.model_validate({"at": datetime.fromisoformat(value), "precision": "second"})
    with pytest.raises(ValidationError, match=REFUSED):
        KeyPart.model_validate({"field_id": "row.at", "kind": "timestamp", "value": value})


@pytest.mark.parametrize("value", LIMITS)
def test_the_first_and_last_instants_are_accepted(value: str) -> None:
    expected = FIRST if value.startswith("0001") else LAST
    assert utc(value) == expected
    assert request(performed_at=value).performed_at == expected
    part = KeyPart.model_validate({"field_id": "row.at", "kind": "timestamp", "value": value})
    assert part.value == expected.isoformat()
    assert part.native() == expected


@pytest.mark.parametrize("value", OUTSIDE)
def test_a_calibration_sample_outside_the_calendar_is_refused(value: str, tmp_path: Path) -> None:
    left, _ = organization_pair(1)
    path = tmp_path / "samples.jsonl"
    path.write_text(canonical({**left.as_json(), "observed_at": value}) + "\n", encoding="ascii")
    with pytest.raises(ValueError, match="invalid calibration sample"):
        load_samples(path)
