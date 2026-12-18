"""Exchange conflicts become review items the operator queue already lists."""

from datetime import datetime

from kn.evidence.facts import fact_key
from kn.evidence.reviews import ReviewItem
from kn.evidence.vocabulary import ReviewKind
from kn.interchange.inventree.export.model import OWNER_EDIT, PlanConflict
from kn.interchange.ledger.keys import digest

_OPENED_BY = "kn.interchange.inventree.export"
_AUDIENCE = "internal"
_OWNER_REASON = "owner_value_differs_from_first_party"
_TIE_REASON = "equal_rank_disagreement"


def review_items(conflicts: tuple[PlanConflict, ...], at: datetime) -> tuple[ReviewItem, ...]:
    """One item per conflict that names a KN object. A template has no KN ID to review."""
    return tuple(item for item in (_item(conflict, at) for conflict in conflicts) if item)


def _item(conflict: PlanConflict, at: datetime) -> ReviewItem | None:
    if not conflict.kn_id:
        return None
    key = fact_key(conflict.kn_id, conflict.field_id, {}, _AUDIENCE)
    candidate = digest(
        {
            "field": conflict.field_id,
            "key": conflict.counterpart_key,
            "resource": conflict.resource,
            "series": conflict.series,
        }
    )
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
