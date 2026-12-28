"""An identity event holds a fetch and an archive record by their typed IDs only."""

from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ValidationError

from kn.identity.model import Seen, SourceKey, Version
from kn.keys.forms import key_form_error
from tests.sample_keys import archive_id, sample_key

DIGEST = "a" * 64
AT = datetime(2026, 1, 1, tzinfo=UTC)
RECORD, FETCH = archive_id("record"), archive_id("fetch")
MALFORMED = (
    "fetch-1",
    DIGEST,
    FETCH.upper(),
    FETCH.removeprefix("urn:uuid:"),
    f"{FETCH}\n",
    "kn:019b76da-a800-7000-8000-000000000001",
    sample_key("claim"),
)


def _version(**changes: Any) -> Version:
    return Version(
        record=SourceKey(source="fixture:source", key="1"),
        version="1",
        content_digest=DIGEST,
        field_hashes=(),
        observed_at=AT,
        code_digest=DIGEST,
        **{"fetch_id": FETCH, "archive_record_id": RECORD, **changes},
    )


def _seen(**changes: Any) -> Seen:
    references = {"fetch_id": FETCH, "archive_record_id": RECORD, **changes}
    return Seen(version_id=DIGEST, observed_at=AT, **references)


@pytest.mark.parametrize("build", [_version, _seen])
def test_a_malformed_reference_is_refused(build: Any) -> None:
    assert build().fetch_id == FETCH
    for name in ("fetch_id", "archive_record_id"):
        for value in MALFORMED:
            with pytest.raises(ValidationError) as refused:
                build(**{name: value})
            assert key_form_error(refused.value) is not None, (name, value)


@pytest.mark.parametrize("build", [_version, _seen])
def test_only_the_fetch_can_be_a_staged_one(build: Any) -> None:
    """A staged book import has no archive fetch; its archive record is always a real one."""
    staged = sample_key("stagedfetch")
    assert build(fetch_id=staged).fetch_id == staged
    with pytest.raises(ValidationError):
        build(archive_record_id=staged)
