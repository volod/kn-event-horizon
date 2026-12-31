"""Exchange conflicts become review items, and the next plan reads what a reviewer decided."""

import json
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime

from kn.interchange.inventree.export.model import OWNER_EDIT, PlanConflict
from kn.interchange.inventree.export.shapes import members
from kn.interchange.ledger.keys import conflict_candidate, value_text
from kn.interchange.ledger.model import LedgerRows
from kn.interchange.sync.model import OpenedConflict
from kn.interchange.sync.receipts import FieldTarget, arrived, latest_writes, receipt_reference
from kn.keys.typed import EXCHANGE_CANDIDATE_FORM
from kn.review.model import Decision
from kn.review.selection import accepts, latest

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
    # Every value that a write left in a field, also the ones before the last.
    landed: Mapping[FieldTarget, frozenset[str]] = field(default_factory=dict)

    @classmethod
    def of(cls, rows: LedgerRows, decisions: Iterable[Decision]) -> "FieldHistory":
        reached = replace(rows, receipts=tuple(filter(arrived, rows.receipts)))
        return cls(_references(rows), _references(reached), verdicts(decisions), _landed(reached))

    def verdict(self, conflict: PlanConflict, counterpart: str) -> Verdict | None:
        """The decision about exactly these two values since the last KN write, if one stands."""
        return self.verdicts.get(_candidate(conflict, counterpart)) if self.verdicts else None


def _references(rows: LedgerRows) -> dict[FieldTarget, str]:
    return {key: receipt_reference(item) for key, item in latest_writes(rows).items()}


def _landed(rows: LedgerRows) -> dict[FieldTarget, frozenset[str]]:
    found: dict[FieldTarget, set[str]] = defaultdict(set)
    for item in rows.receipts:
        if item.written is not None:
            value = json.loads(item.written.value)
            texts = {member for member in members(value) if isinstance(member, str)}
            found[item.resource, item.counterpart_key, item.field_id] |= texts
    return {target: frozenset(values) for target, values in found.items()}


def verdicts(decisions: Iterable[Decision]) -> dict[str, Verdict]:
    """The decision that holds for each exchange candidate, by the rule of the review queue."""
    return {
        candidate: Verdict(event.decision_id, accepts(event))
        for candidate, event in latest(decisions).items()
        if EXCHANGE_CANDIDATE_FORM.accepts(candidate)
    }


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
