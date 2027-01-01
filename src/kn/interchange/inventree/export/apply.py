"""Apply one approved plan: place objects in dependency order, then read every write back.

A second apply finds the receipts and sends nothing. A counterpart edit is observed and
reviewed; it is not written over. A field that changed since the plan is left alone and reported
(`stale`), and so are a part whose company lost its role (`unflagged`) and an observation that was
deleted since then (`gone`). An object that InvenTree refuses is left out with what refers to it
(`refused`). An apply that stopped resumes (`place`).
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime

from kn.evidence.reviews import ReviewItem
from kn.interchange.inventree.export.errors import GoneError, RefusedError
from kn.interchange.inventree.export.gone import REPLACED, Gone
from kn.interchange.inventree.export.model import (
    METADATA,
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
    create_log,
    place,
)
from kn.interchange.inventree.export.refused import Refused, RefusedObject
from kn.interchange.inventree.export.review import FieldHistory, opened_conflicts
from kn.interchange.inventree.export.roles import ROLE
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
    gone: tuple[LeftObject, ...] = ()
    refused: tuple[RefusedObject, ...] = ()
    # Left out because they refer to a refused object.
    waiting: tuple[LeftObject, ...] = ()


@dataclass(slots=True)
class _Done:
    """What the field writes of one apply have come to so far."""

    receipts: list[Receipt] = field(default_factory=list)
    changed: list[ChangedField] = field(default_factory=list)
    skipped: int = 0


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
    plan = replace(plan, conflicts=_unanswered(plan, session))
    _own(session, owners, plan)
    owned = {(row.resource, row.field_id) for row in owners if row.owner == "kn"}
    keys = _shared(writer, bound_keys(session))
    claims = _conflicts(plan, session, keys, at, origin)
    done = _Done()
    unflagged, gone = Unflagged(writer, adapter, keys), Gone(writer, keys)
    refused = Refused(adapter, keys)
    for item in plan.objects:
        require_current()
        if refused.leaves(item) or unflagged.leaves(item) or gone.leaves(item):
            continue
        try:
            placed = place(item, session, writer, adapter, keys, owned, at, origin)
            unflagged.placed(item, placed)
            gone.placed(item, placed)
            _fields(item, placed, session, writer, unflagged, at, done)
        except RefusedError as error:
            refused.refuse(item, error.fields)
        except GoneError:
            if item.resource not in REPLACED:
                raise
            gone.leave(item)
    done.changed.extend(item for item in unflagged.changed if item not in done.changed)
    opened = opened_conflicts(plan.conflicts, plan.instance, at)
    # The journal comes first: a rebuild opens the items again from it.
    record_reviews(open_conflicts(session.journal, opened))
    logger.info(
        "applied inventree plan %s receipts=%s claims=%s skipped=%s changed=%s left=%s gone=%s"
        " refused=%s waiting=%s",
        plan.plan_id,
        len(done.receipts),
        claims,
        done.skipped,
        len(done.changed),
        len(unflagged.left),
        len(gone.left),
        len(refused.objects),
        len(refused.waiting),
    )
    return ApplyResult(
        plan.plan_id,
        tuple(done.receipts),
        claims,
        done.skipped,
        tuple(done.changed),
        tuple(unflagged.left),
        tuple(gone.left),
        tuple(refused.objects),
        tuple(refused.waiting),
    )


def _fields(
    item: ObjectChange,
    placed: Placed,
    session: Session,
    writer: Writer,
    unflagged: Unflagged,
    at: datetime,
    done: _Done,
) -> None:
    """Send the planned fields of one object, except those that need no write or have changed.

    When InvenTree refuses one, the rest of the object is not sent."""
    for change in sorted(item.fields, key=_turn):
        write = _unrefused(session, writer, _write(placed.binding, change, at))
        found = _standing(session, writer, placed, item, change, write, unflagged)
        if found == "held":
            done.skipped += 1
        elif found == "changed":
            done.changed.append(changed_field(item, placed, change))
        else:
            done.receipts.append(_perform(session, writer, write))


def _turn(change: FieldChange) -> tuple[bool, bool]:
    """The flags of a company go first, because its parts need them. The metadata goes last, so that the
    new details of a parameter never stand beside a value whose change was refused."""
    return (change.carrier == METADATA, change.field_id != ROLE)


def _perform(session: Session, writer: Writer, write: Write) -> Receipt:
    """Send one field. A refused write is recorded before its read-back gives it a receipt."""
    calls = _Calls(writer, write.after.value)
    try:
        return session.perform(calls, write)
    except RefusedError:
        create_log(session).refuse_write(session.operation(write))
        session.perform(calls, write)
        raise


def _unrefused(session: Session, writer: Writer, write: Write) -> Write:
    """The same write as a new operation when InvenTree refused it before.

    The ledger never sends an operation twice. Nothing of a refused one landed, so its receipt starts
    another one, as it does in a new plan."""
    log = create_log(session)
    while log.refused_write(session.operation(write)):
        receipt = session.perform(_Calls(writer, write.after.value), write)
        write = replace(write, last_receipt=receipt_reference(receipt))
    return write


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


def _unanswered(plan: ExportPlan, session: Session) -> tuple[PlanConflict, ...]:
    """The conflicts whose field KN has not written since the plan. The others are settled."""
    if not plan.conflicts:
        return ()
    arrived = FieldHistory.of(session.rows(), ()).arrived
    return tuple(
        item
        for item in plan.conflicts
        if arrived.get((item.resource, item.counterpart_key, item.field_id)) == item.last_receipt
    )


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
