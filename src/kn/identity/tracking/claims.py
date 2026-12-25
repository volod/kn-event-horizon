"""Claims and confirmations that a planned change set implies."""

from collections.abc import Sequence
from typing import Protocol

from kn.evidence.model import Claim, Confirmation
from kn.evidence.records import Record
from kn.evidence.values import Missing
from kn.evidence.vocabulary import ChangeKind
from kn.identity.model import Change, FieldChange
from kn.identity.tracking.changes import Tracked
from kn.identity.tracking.delivery import Delivery, Reading
from kn.identity.tracking.fields import Fields
from kn.review.model import Instant

# Change classes that create a claim, and the claim's change kind.
CLAIM_KINDS: dict[Change, ChangeKind] = {
    "added": "added",
    "changed": "changed",
    "emptied": "emptied",
    "removed": "emptied",
}


class MissingPredecessor(ValueError):
    """The claim that a change follows is not stored; its record's earlier versions come first."""


class ClaimIndex(Protocol):
    def stored_claims(
        self, record_id: str, field_id: str, version_id: str, item_key: str | None
    ) -> Sequence[str]:
        """Every stored claim a record version made for a scalar field or set member."""
        ...


def evidence_rows(
    tracked: Tracked, delivery: Delivery, claims: ClaimIndex, recorded_at: Instant
) -> tuple[Record, ...]:
    """Claims and confirmations for the stated scalar fields and set members.

    A claim the version already made, for example before a later merge moved the record, is
    kept and not written again.
    """
    stated: dict[tuple[str, str | None], Reading] = {
        (item.field_id, None): item for item in delivery.statements
    }
    for group in delivery.sets:
        stated.update(((group.field_id, item.item_key), item) for item in group.items)
    removals = {group.field_id: Reading(locator=group.locator) for group in delivery.sets}
    record_id = delivery.record.record_id
    result: list[Record] = []
    for change in tracked.changes:
        if change.change == "unchanged":
            item = stated[change.slot]
            result.append(
                Confirmation(
                    claim_key=_previous(claims, record_id, change, tracked.baseline),
                    source_version_id=tracked.version_id,
                    evidence=delivery.evidence(item.locator, recorded_at),
                    observed_at=delivery.observed_at,
                    recorded_at=recorded_at,
                )
            )
            continue
        if change.change not in CLAIM_KINDS:
            continue
        if _stored(claims, record_id, change, tracked.version_id) is not None:
            continue
        item = removals[change.field_id] if change.change == "removed" else stated[change.slot]
        result.append(_claim(tracked, delivery, claims, change, item, recorded_at))
    return tuple(result)


def _claim(
    tracked: Tracked,
    delivery: Delivery,
    claims: ClaimIndex,
    change: FieldChange,
    item: Reading,
    recorded_at: Instant,
) -> Claim:
    record_id = delivery.record.record_id
    supersedes = None
    if change.change != "added":
        supersedes = _previous(claims, record_id, change, tracked.baseline)
    return Claim(
        kn_id=tracked.kn_id,
        field_id=change.field_id,
        source_item_key=change.item_key,
        conditions=item.conditions,
        source_id=delivery.record.source,
        record_id=record_id,
        source_version_id=tracked.version_id,
        change_set_id=tracked.change_set_id,
        change_kind=CLAIM_KINDS[change.change],
        supersedes=supersedes,
        evidence=delivery.evidence(item.locator, recorded_at),
        original_value=item.original_value,
        original_unit=item.original_unit,
        value=item.value if item.value is not None else Missing(reason="source_empty"),
        assertion_type=delivery.assertion_type,
        evidence_class=delivery.evidence_class,
        event=item.event,
        published=item.published,
        valid_from=item.valid_from,
        valid_to=item.valid_to,
        revision_kind=item.revision_kind if supersedes is not None else None,
        observed_at=delivery.observed_at,
        recorded_at=recorded_at,
    )


def _stored(claims: ClaimIndex, record_id: str, change: FieldChange, version_id: str) -> str | None:
    """The one claim a version made for a slot; tracking writes no second one, so two are refused."""
    keys = claims.stored_claims(record_id, change.field_id, version_id, change.item_key)
    if len(keys) > 1:
        raise ValueError(f"a record version holds several claims for {change.field_id}")
    return keys[0] if keys else None


def _previous(claims: ClaimIndex, record_id: str, change: FieldChange, baseline: Fields) -> str:
    known = baseline.previous(change)
    key = _stored(claims, record_id, change, known.version_id)
    if key is None:
        raise MissingPredecessor(
            f"the record's previous claim for {change.field_id} is missing; "
            "track its earlier versions first"
        )
    return key
