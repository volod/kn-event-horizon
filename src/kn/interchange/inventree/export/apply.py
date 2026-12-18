"""Apply one approved plan: create in dependency order, then read every write back.

A second apply finds the receipts and sends nothing. A counterpart edit is observed and
reviewed; it is not written over.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from kn.evidence.reviews import ReviewItem
from kn.interchange.inventree.export.errors import ExportError
from kn.interchange.inventree.export.model import (
    ExportPlan,
    FieldChange,
    ObjectChange,
    PlanConflict,
)
from kn.interchange.inventree.export.review import review_items
from kn.interchange.inventree.mapping import ResourceMapping
from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.ledger.keys import digest, value_text
from kn.interchange.ledger.model import Binding, FieldOwner, Provenance, Receipt
from kn.interchange.model import EXPORT_POLICIES
from kn.interchange.sync.compare import snapshot
from kn.interchange.sync.model import Observation, Write
from kn.interchange.sync.session import Session

logger = logging.getLogger(__name__)
_VERSION = "1"
_OWNER_RANK = "owner_entered"
_KN_RANK = "first_party"
_TIED = "owner_entered"


class Writer(Protocol):
    """The counterpart calls apply makes. `write` and `read` use canonical JSON text."""

    def create(self, resource: str, body: dict[str, object]) -> str:
        """Create one object and return its counterpart key."""

    def write(self, resource: str, key: str, field_id: str, value: str) -> None:
        """Send one field value."""

    def read(self, resource: str, key: str, field_id: str) -> str:
        """Return the counterpart's current JSON value."""

    def metadata(self, model: str, key: str, kn_id: str, version: str) -> None:
        """Store the KN binding on the object's metadata."""


@dataclass(frozen=True, slots=True)
class ApplyResult:
    """What one apply changed, recorded, or left as it was."""

    plan_id: str
    receipts: tuple[Receipt, ...]
    claims: int
    skipped: int


class _Calls:
    """The sync session's counterpart, delegated to the writer."""

    def __init__(self, writer: Writer) -> None:
        self.writer = writer

    def write(self, resource: str, key: str, field_id: str, value: str) -> None:
        self.writer.write(resource, key, field_id, value)

    def read(self, resource: str, key: str, field_id: str) -> str:
        return self.writer.read(resource, key, field_id)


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
) -> ApplyResult:
    """Run the plan once. A later call with the same plan does not send it again."""
    _own(session, owners, plan)
    calls = _Calls(writer)
    keys = _shared(writer, _keys(session))
    claims = _conflicts(plan, session, keys, at, origin)
    receipts: list[Receipt] = []
    skipped = 0
    for item in plan.objects:
        binding = _object(item, session, writer, adapter, keys, at, origin)
        for field in item.fields:
            if _done(session, binding, field):
                skipped += 1
                continue
            receipts.append(session.perform(calls, _write(binding, field, at)))
    items = review_items(plan.conflicts, at)
    record_reviews(items)
    logger.info(
        "applied inventree plan %s receipts=%s claims=%s skipped=%s",
        plan.plan_id,
        len(receipts),
        claims,
        skipped,
    )
    return ApplyResult(plan.plan_id, tuple(receipts), claims, skipped)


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
        binding = _require_binding(session, plan, item, keys, at, origin)
        session.observe(_observation(binding, item, at))
        count += 1
    return count


def _object(
    item: ObjectChange,
    session: Session,
    writer: Writer,
    adapter: InventreeProfile,
    keys: dict[tuple[str, str, str], str],
    at: datetime,
    origin: str,
) -> Binding:
    existing = _stored(session, item)
    if existing is not None:
        keys[_key(item)] = existing.counterpart_key
        return existing
    mapping = adapter.resource(item.resource)
    body = _body(item, mapping, keys)
    key = writer.create(item.resource, body)
    if mapping is not None and mapping.binding == "metadata" and mapping.model is not None:
        writer.metadata(mapping.model, key, item.kn_id, _VERSION)
    binding = _binding(session, item, key, at, origin)
    session.bind(binding)
    keys[_key(item)] = key
    return binding


def _body(
    item: ObjectChange, mapping: ResourceMapping | None, keys: dict[tuple[str, str, str], str]
) -> dict[str, object]:
    body = {key: _resolve(value, keys) for key, value in item.wire.items()}
    natives = {} if mapping is None else {field.native: field for field in mapping.fields}
    for field in item.fields:
        if field.carrier != "native":
            continue
        mapped = natives.get(field.native)
        body[field.native] = True if mapped is not None and mapped.values else field.after
    return body


def _resolve(value: object, keys: dict[tuple[str, str, str], str]) -> object:
    if isinstance(value, dict) and set(value) >= {"resource", "kn_id", "series"}:
        found = keys.get((str(value["resource"]), str(value["kn_id"]), str(value["series"])))
        if found is None:
            raise ExportError("reference", "the plan names an object that is not bound")
        return int(found) if found.isdecimal() else found
    return value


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


def _require_binding(
    session: Session,
    plan: ExportPlan,
    item: PlanConflict,
    keys: dict[tuple[str, str, str], str],
    at: datetime,
    origin: str,
) -> Binding:
    current = _match(session, item.resource, item.kn_id, item.series)
    if current is not None:
        return current
    change = ObjectChange(
        item.resource,
        item.class_id,
        item.kn_id,
        item.series,
        "update",
        item.counterpart_key,
        (),
        {},
        "owner_private",
    )
    binding = _binding(session, change, item.counterpart_key, at, origin)
    session.bind(binding)
    keys[_key(change)] = item.counterpart_key
    return binding


def _binding(session: Session, item: ObjectChange, key: str, at: datetime, origin: str) -> Binding:
    rights = item.rights if item.rights in EXPORT_POLICIES else "owner_private"
    return Binding(
        session.counterpart_id,
        item.resource,
        item.class_id,
        key,
        item.kn_id,
        _VERSION,
        at,
        "active",
        "none",
        None,
        None,
        rights,
        Provenance(
            digest({"key": key, "resource": item.resource, "series": item.series}),
            f"{origin.rstrip('/')}/{item.resource}/{key}",
            at,
            rights,
            _VERSION,
        ),
        item.series,
    )


def _stored(session: Session, item: ObjectChange) -> Binding | None:
    return _match(session, item.resource, item.kn_id, item.series)


def _match(session: Session, resource: str, kn_id: str, series: str) -> Binding | None:
    for item in session.rows().bindings:
        if item.ended_at is None and (item.resource, item.kn_id, item.series) == (
            resource,
            kn_id,
            series,
        ):
            return item
    return None


def _done(session: Session, binding: Binding, field: FieldChange) -> bool:
    text = value_text(field.after)
    for receipt in session.rows().receipts:
        written = receipt.written
        same = (receipt.resource, receipt.counterpart_key, receipt.field_id) == (
            binding.resource,
            binding.counterpart_key,
            field.field_id,
        )
        if same and receipt.outcome == "read_back_equal" and written is not None:
            return written.value == text
    return False


def _keys(session: Session) -> dict[tuple[str, str, str], str]:
    return {
        (item.resource, item.kn_id, item.series): item.counterpart_key
        for item in session.rows().bindings
        if item.ended_at is None
    }


def _key(item: ObjectChange) -> tuple[str, str, str]:
    return (item.resource, item.kn_id, item.series)
