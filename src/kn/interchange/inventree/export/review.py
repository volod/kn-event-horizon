"""Exchange conflicts become review items, and the next plan reads what a reviewer decided."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime

from kn.interchange.inventree.export.model import OWNER_EDIT, PlanConflict
from kn.interchange.ledger.keys import conflict_candidate, value_text
from kn.interchange.ledger.model import LedgerRows
from kn.interchange.sync.model import OpenedConflict
from kn.interchange.sync.receipts import FieldTarget, arrived, latest_writes, receipt_reference
from kn.keys.typed import EXCHANGE_CANDIDATE_FORM
from kn.review.model import Decision
from kn.review.selection import active

_OWNER_REASON = "owner_value_differs_from_first_party"
_TIE_REASON = "equal_rank_disagreement"


@dataclass(frozen=True, slots=True)
class Verdict:
    """A decision in force. An accepted one keeps the counterpart value, a rejected one KN's."""

    decision_id: str
    accepted: bool


@dataclass(frozen=True, slots=True)
class FieldHistory:
    """What the exchange journal and the review queue already say about the fields of a plan."""

    receipts: Mapping[FieldTarget, str] = field(default_factory=dict)
    # The last write of each field that reached the counterpart. A question holds until the next one.
    arrived: Mapping[FieldTarget, str] = field(default_factory=dict)
    verdicts: Mapping[str, Verdict] = field(default_factory=dict)

    @classmethod
    def of(cls, rows: LedgerRows, decisions: Iterable[Decision]) -> "FieldHistory":
        reached = replace(rows, receipts=tuple(filter(arrived, rows.receipts)))
        return cls(_references(rows), _references(reached), verdicts(decisions))

    def verdict(self, conflict: PlanConflict, counterpart: str) -> Verdict | None:
        """The decision about exactly these two values since the last KN write, if one stands."""
        return self.verdicts.get(_candidate(conflict, counterpart)) if self.verdicts else None


def _references(rows: LedgerRows) -> dict[FieldTarget, str]:
    return {key: receipt_reference(item) for key, item in latest_writes(rows).items()}


def verdicts(decisions: Iterable[Decision]) -> dict[str, Verdict]:
    """Decisions in force by exchange candidate. A revoked or a disputed one is not in force."""
    found: dict[str, Verdict] = {}
    for event in sorted(active(decisions), key=lambda item: (item.recorded_at, item.decision_id)):
        choice = event.queue
        if choice is None or not EXCHANGE_CANDIDATE_FORM.accepts(choice.selected or ""):
            continue
        assert choice.selected is not None
        if event.outcome == "revoke":
            found.pop(choice.selected, None)
        else:
            found[choice.selected] = Verdict(event.decision_id, event.outcome != "reject")
    return found


def opened_conflicts(
    conflicts: tuple[PlanConflict, ...], counterpart: str, at: datetime
) -> tuple[OpenedConflict, ...]:
    """One entry per conflict that names a KN object. A template has no KN ID to review."""
    return tuple(_opened(item, counterpart, at) for item in conflicts if item.kn_id)


def _opened(conflict: PlanConflict, counterpart: str, at: datetime) -> OpenedConflict:
    owner_edit = conflict.reason == OWNER_EDIT
    return OpenedConflict(
        kind="owner_override" if owner_edit else "fact_conflict",
        reason_code=_OWNER_REASON if owner_edit else _TIE_REASON,
        counterpart_id=counterpart,
        resource=conflict.resource,
        counterpart_key=conflict.counterpart_key,
        series=conflict.series,
        kn_id=conflict.kn_id,
        field_id=conflict.field_id,
        kn_value=value_text(conflict.kn_value),
        counterpart_value=value_text(conflict.counterpart_value),
        last_receipt=conflict.last_receipt,
        opened_at=at,
    )


def _candidate(conflict: PlanConflict, counterpart: str) -> str:
    return conflict_candidate(
        counterpart=counterpart,
        resource=conflict.resource,
        key=conflict.counterpart_key,
        series=conflict.series,
        field_id=conflict.field_id,
        kn_value=value_text(conflict.kn_value),
        counterpart_value=value_text(conflict.counterpart_value),
        last_receipt=conflict.last_receipt,
    )
