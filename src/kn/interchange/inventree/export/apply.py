"""Apply one approved plan: place objects in dependency order, then read every write back.

A second apply finds the receipts and sends nothing. A counterpart edit is observed and
reviewed; it is not written over. A field that changed since the plan is left alone and reported
(`stale`), and so is a part whose company lost its role (`unflagged`). An apply that stopped
resumes (`place`).
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from kn.evidence.reviews import ReviewItem
from kn.interchange.inventree.export.model import (
    ExportPlan,
    FieldChange,
    ObjectChange,
    PlanConflict,
)
from kn.interchange.inventree.export.place import (
    Placed,
    Writer,
    bind_conflict,
    bound_keys,
    place,
)
from kn.interchange.inventree.export.review import opened_conflicts
from kn.interchange.inventree.export.stale import ChangedField, Standing, changed_field, standing
from kn.interchange.inventree.export.unflagged import LeftObject, Unflagged
from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.ledger.keys import value_text
from kn.interchange.ledger.model import Binding, FieldOwner, Receipt
from kn.interchange.sync.compare import snapshot
from kn.interchange.sync.model import Observation, Write
from kn.interchange.sync.receipts import latest_writes, receipt_reference
from kn.interchange.sync.reviews import open_conflicts
from kn.interchange.sync.session import Session

logger = logging.getLogger(__name__)
__all__ = ["ApplyResult", "Writer", "apply_plan"]
_OWNER_RANK = "owner_entered"
_KN_RANK = "first_party"
_TIED = "owner_entered"


@dataclass(frozen=True, slots=True)
class ApplyResult:
    """What one apply changed, recorded, or left as it was."""

    plan_id: str
    receipts: tuple[Receipt, ...]
    claims: int
    skipped: int
    changed: tuple[ChangedField, ...] = ()
    left: tuple[LeftObject, ...] = ()


class _Calls:
    """The sync session's counterpart for one field write, delegated to the writer."""

    def __init__(self, writer: Writer, intended: str) -> None:
        self.writer = writer
        self.intended = intended

    def write(self, resource: str, key: str, field_id: str, value: str) -> None:
        self.writer.write(resource, key, field_id, value)

    def read(self, resource: str, key: str, field_id: str) -> str:
        return self.writer.read(resource, key, field_id, self.intended)


def apply_plan(
    plan: ExportPlan,
    *,
    session: Session,
    writer: Writer,
    adapter: InventreeProfile,
    owners: tuple[FieldOwner, ...],
    at: datetime,
    origin: str,
    record_reviews: Callable[[tuple[ReviewItem, ...]], None],
    require_current: Callable[[], None],
) -> ApplyResult:
    """Run the plan once. A later call with the same plan does not send it again.

    `require_current` stops the apply before the next object when an identity change overtook the
    plan or its evidence was withdrawn.
    """
    _own(session, owners, plan)
    owned = {(row.resource, row.field_id) for row in owners if row.owner == "kn"}
    keys = _shared(writer, bound_keys(session))
    claims = _conflicts(plan, session, keys, at, origin)
    receipts: list[Receipt] = []
    changed: list[ChangedField] = []
    skipped = 0
    unflagged = Unflagged(writer, adapter, keys)
    for item in plan.objects:
        require_current()
        if unflagged.leaves(item):
            continue
        placed = place(item, session, writer, adapter, keys, owned, at, origin)
        unflagged.placed(item, placed)
        for field in item.fields:
            write = _write(placed.binding, field, at)
            found = _standing(session, writer, placed, item, field, write, unflagged)
            if found == "held":
                skipped += 1
                continue
            if found == "changed":
                changed.append(changed_field(item, placed, field))
                continue
            calls = _Calls(writer, value_text(field.after))
            receipts.append(session.perform(calls, write))
    changed.extend(item for item in unflagged.changed if item not in changed)
    opened = opened_conflicts(plan.conflicts, plan.instance, at)
    # The journal comes first: a rebuild opens the items again from it.
    record_reviews(open_conflicts(session.journal, opened))
    logger.info(
        "applied inventree plan %s receipts=%s claims=%s skipped=%s changed=%s left=%s",
        plan.plan_id,
        len(receipts),
        claims,
        skipped,
        len(changed),
        len(unflagged.left),
    )
    return ApplyResult(
        plan.plan_id, tuple(receipts), claims, skipped, tuple(changed), tuple(unflagged.left)
    )


def _shared(
    writer: Writer, keys: dict[tuple[str, str, str], str]
) -> dict[tuple[str, str, str], str]:
    """A writer that holds `keys` sees bindings created later in this apply."""
    shared = getattr(writer, "keys", None)
    if not isinstance(shared, dict):
        return keys
    shared.clear()
    shared.update(keys)
    return shared


def _own(session: Session, owners: tuple[FieldOwner, ...], plan: ExportPlan) -> None:
    needed = {(item.resource, field.field_id) for item in plan.objects for field in item.fields}
    needed.update((item.resource, item.field_id) for item in plan.conflicts)
    for owner in owners:
        if (owner.resource, owner.field_id) in needed:
            session.own(owner)


def _conflicts(
    plan: ExportPlan,
    session: Session,
    keys: dict[tuple[str, str, str], str],
    at: datetime,
    origin: str,
) -> int:
    count = 0
    for item in plan.conflicts:
        binding = bind_conflict(session, plan, item, keys, at, origin)
        session.observe(_observation(binding, item, at))
        count += 1
    return count


def _write(binding: Binding, field: FieldChange, at: datetime) -> Write:
    before = snapshot("0", None) if field.before is None else snapshot("1", field.before)
    return Write(
        binding,
        field.field_id,
        "kn",
        before,
        snapshot("2", field.after),
        at,
        binding.rights,
        field.scale,
        field.last_receipt,
    )


def _observation(binding: Binding, item: PlanConflict, at: datetime) -> Observation:
    tied = item.reason != "owner_edit"
    return Observation(
        binding,
        item.field_id,
        item.kn_value,
        item.kn_value,
        item.counterpart_value,
        None if tied else item.kn_value,
        _OWNER_RANK,
        _TIED if tied else _KN_RANK,
        at,
        item.scale,
    )


def _standing(
    session: Session,
    writer: Writer,
    placed: Placed,
    item: ObjectChange,
    field: FieldChange,
    write: Write,
    unflagged: Unflagged,
) -> Standing:
    """What to do with one planned write, also when the company that it names lost its role."""
    if _done(session, placed.binding, field):
        return "held"
    found = standing(session, writer, placed, item, field, write)
    if found == "send" and item.action == "update" and unflagged.lost(field.field_id, field.after):
        return "changed"
    return found


def _done(session: Session, binding: Binding, field: FieldChange) -> bool:
    """A write since the plan was built read the planned value back."""
    target = (binding.resource, binding.counterpart_key, field.field_id)
    latest = latest_writes(session.rows()).get(target)
    if latest is None or latest.outcome != "read_back_equal" or latest.written is None:
        return False
    if receipt_reference(latest) == field.last_receipt:
        # The counterpart changed after that write, and this change answers it.
        return False
    return latest.written.value == value_text(field.after)
