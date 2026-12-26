"""Exchange conflicts become review items the operator queue already lists."""

from datetime import datetime

from kn.evidence.facts import fact_key
from kn.evidence.reviews import ReviewItem
from kn.evidence.vocabulary import ReviewKind
from kn.interchange.inventree.export.model import OWNER_EDIT, PlanConflict
from kn.keys.registry import derive

_OPENED_BY = "kn.interchange.inventree.export"
_AUDIENCE = "internal"
_OWNER_REASON = "owner_value_differs_from_first_party"
_TIE_REASON = "equal_rank_disagreement"


def review_items(
    conflicts: tuple[PlanConflict, ...], counterpart: str, at: datetime
) -> tuple[ReviewItem, ...]:
    """One item per conflict that names a KN object. A template has no KN ID to review."""
    found = (_item(conflict, counterpart, at) for conflict in conflicts)
    return tuple(item for item in found if item)


def _item(conflict: PlanConflict, counterpart: str, at: datetime) -> ReviewItem | None:
    if not conflict.kn_id:
        return None
    key = fact_key(conflict.kn_id, conflict.field_id, {}, _AUDIENCE)
    # Two counterparts may give their own objects one native key, so the candidate names both.
    candidate = derive(
        "xcandidate",
        {
            "counterpart": counterpart,
            "field": conflict.field_id,
            "resource": conflict.resource,
            "counterpart_key": conflict.counterpart_key,
            "series": conflict.series,
        },
    ).text
    if conflict.reason == OWNER_EDIT:
        return _review(conflict, at, "owner_override", _OWNER_REASON, key, candidate)
    return _review(conflict, at, "fact_conflict", _TIE_REASON, key, candidate)


def _review(
    conflict: PlanConflict,
    at: datetime,
    kind: ReviewKind,
    reason: str,
    key: str,
    candidate: str,
) -> ReviewItem:
    return ReviewItem(
        kind=kind,
        kn_id=conflict.kn_id,
        field_id=conflict.field_id,
        fact_key=key,
        candidates=(candidate,),
        reason_code=reason,
        opened_by=_OPENED_BY,
        opened_at=at,
    )
