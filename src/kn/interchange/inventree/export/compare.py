"""Compare one field of a KN object with what InvenTree holds: a write, a conflict or nothing."""

from dataclasses import dataclass, field

from kn.interchange.inventree.export.choose import Candidate
from kn.interchange.inventree.export.model import (
    METADATA,
    OWNER_EDIT,
    TIED_RANK,
    FieldChange,
    PlanConflict,
)
from kn.interchange.inventree.export.review import FieldHistory
from kn.interchange.inventree.export.shapes import Group, Link, Remote, holds
from kn.interchange.ledger.model import Binding
from kn.interchange.model import InterchangeContract
from kn.interchange.sync.compare import decide
from kn.interchange.sync.model import ACTION_REVIEW, Decision, FieldView
from kn.interchange.sync.sent import Sent, SentValues, keeps

_KN_RANK = "first_party"
_OWNER_RANK = "owner_entered"


@dataclass(frozen=True, slots=True)
class Compared:
    """What a field is compared with besides the counterpart value."""

    instance: str
    contract: InterchangeContract
    last_writes: SentValues
    history: FieldHistory
    bound: dict[Link, str]
    # Objects found by their natural key. Apply binds one only when it has a change of its own.
    matched: dict[Link, str] = field(default_factory=dict)
    # The source ID of the instance: a value with it was read from this counterpart.
    source: str | None = None


def differences(
    group: Group,
    remote: Remote,
    binding: Binding | None,
    compared: Compared,
) -> tuple[tuple[FieldChange, ...], tuple[PlanConflict, ...]]:
    key = "" if binding is None else binding.counterpart_key
    found = [
        _difference(group, key, item, _current(remote, item, compared), compared)
        for item in group.fields
        if not _unread(remote, key, item, compared)
    ]
    return (
        tuple(item for item in found if isinstance(item, FieldChange)),
        tuple(item for item in found if isinstance(item, PlanConflict)),
    )


def _current(remote: Remote, item: Candidate, compared: Compared) -> object:
    """What InvenTree holds. A reference is the KN ID of its object when that one is known."""
    link = remote.links.get(item.field_id)
    if link is None:
        return remote.values.get(item.field_id)
    if (kn_id := compared.bound.get(link)) is not None:
        return kn_id
    return item.value if compared.matched.get(link) == item.value else link.document()


def _unread(remote: Remote, key: str, item: Candidate, compared: Compared) -> bool:
    """The metadata was not read, because KN's value is still the last one that it wrote."""
    if item.carrier != METADATA or item.field_id in remote.values:
        return False
    return keeps(compared.last_writes.get((remote.resource, key, item.field_id), ()), item.value)


def _difference(
    group: Group, key: str, item: Candidate, current: object, compared: Compared
) -> FieldChange | PlanConflict | None:
    """The write or the conflict of one field, or None when there is nothing to do."""
    if holds(compared.contract, item.field_id, item.value, current, item.scale):
        return None
    # KN has the value from this very instance, which holds none now, so the owner took it out.
    removed = (
        _empty(current)
        and item.source_id is not None
        and item.source_id == compared.source
        and not compared.last_writes.get((group.resource, key, item.field_id))
    )
    return settled(group, key, item, current, compared, removed=removed)


def settled(
    group: Group,
    key: str,
    item: Candidate,
    current: object,
    compared: Compared,
    *,
    removed: bool,
) -> FieldChange | PlanConflict | None:
    """What to do with a value that InvenTree lacks. `removed`: the owner took it out."""
    target = (group.resource, key, item.field_id)
    receipt = compared.history.receipts.get(target)
    decision = _decision(item, current, compared.last_writes.get(target, ()), compared.contract)
    if decision.write and not removed:
        return change(item, current, receipt)
    if (decision.claim is None and not removed) or not key:
        return None
    reason = TIED_RANK if decision.action == ACTION_REVIEW else OWNER_EDIT
    arrived = compared.history.arrived.get(target)
    conflict = _conflict(group, key, item, current, reason, arrived)
    verdict = compared.history.verdict(conflict, compared.instance)
    if verdict is None:
        return conflict
    return None if verdict.accepted else change(item, current, receipt, verdict.decision_id)


def _decision(
    item: Candidate, current: object, sent: tuple[Sent, ...], contract: InterchangeContract
) -> Decision:
    spec = contract.fields_by_id.get(item.field_id)
    last = sent[0].value if sent else None
    if not sent:
        base: object = current if _empty(current) else item.value
    elif any(_left(contract, item, value.value, current) for value in sent):
        # The counterpart keeps a value that KN left there, so only KN can have changed.
        base = last = current
    else:
        base = last
    return decide(
        FieldView(
            field_id=item.field_id,
            owner="kn",
            base=base,
            kn=item.value,
            counterpart=current,
            last_write=last,
            claim_rank=_OWNER_RANK,
            kn_rank=_KN_RANK,
            value_kind=None if spec is None else spec.value_kind,
            unit=None if spec is None else spec.unit,
            scale=item.scale,
        )
    )


def change(
    item: Candidate, before: object, receipt: str | None = None, decision: str | None = None
) -> FieldChange:
    return FieldChange(
        item.field_id,
        item.native,
        "kn",
        before,
        item.value,
        item.scale,
        item.carrier,
        receipt,
        decision,
    )


def _conflict(
    group: Group, key: str, item: Candidate, current: object, reason: str, receipt: str | None
) -> PlanConflict:
    return PlanConflict(
        group.resource,
        group.class_id,
        group.kn_id,
        group.series,
        key,
        item.field_id,
        item.value,
        current,
        reason,
        item.scale,
        receipt,
    )


def _left(contract: InterchangeContract, item: Candidate, sent: object, current: object) -> bool:
    if sent is None:
        return _empty(current)
    return holds(contract, item.field_id, sent, current, item.scale)


def _empty(value: object) -> bool:
    return value is None or value == "" or value == []
