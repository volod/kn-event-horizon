"""The claim that takes the place of a withdrawn one, because its source stated the same again.

A withdrawal covers its own capture. The first kept capture that repeats the reading then holds the
value, with evidence and a key of its own. The new claim copies what the withdrawn one came after and
before, and the claims beside it keep naming the withdrawn one.
"""

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from kn.evidence.model import Claim, Evidence
from kn.evidence.values import Missing
from kn.evidence.vocabulary import ChangeKind
from kn.identity.tracking.delivery import Reading
from kn.identity.tracking.stored import Ended

# What a reading states. Its hash binds all of it but the original text of an empty statement.
_STATED = (
    "conditions",
    "original_value",
    "original_unit",
    "value",
    "event",
    "published",
    "valid_from",
    "valid_to",
)


def content(stated: Reading | Claim) -> dict[str, Any]:
    """What a statement or a claim says, in a form that is the same for both."""
    found = {name: getattr(stated, name) for name in _STATED}
    if found["value"] is None or found["value"] == Missing(reason="source_empty"):
        found |= {"value": Missing(reason="source_empty"), "original_value": None}
    return found


def renewal(
    key: str,
    ended: Ended,
    stated: Mapping[str, Any],
    evidence: Evidence,
    *,
    slot: tuple[str, str | None],
    record_id: str,
    version_id: str,
    observed_at: datetime,
    recorded_at: datetime,
) -> Claim:
    """The claim in the place `key`, as the capture of the evidence stated it."""
    empty = stated["value"] == Missing(reason="source_empty")
    changed: ChangeKind = "added" if ended.supersedes is None else "changed"
    return Claim(
        kn_id=ended.kn_id,
        field_id=slot[0],
        source_item_key=slot[1],
        source_id=evidence.source_id,
        record_id=record_id,
        source_version_id=version_id,
        change_kind="emptied" if empty else changed,
        supersedes=ended.supersedes,
        precedes=ended.precedes,
        renews=key,
        revision_kind=ended.revision_kind,
        evidence=evidence,
        assertion_type=ended.assertion_type,
        evidence_class=ended.evidence_class,
        observed_at=observed_at,
        # No claim is recorded before the one whose place it takes.
        recorded_at=max(recorded_at, ended.recorded_at),
        **stated,
    )
