"""Record bindings, ownership and comparisons in one counterpart journal."""

from dataclasses import replace
from datetime import datetime
from pathlib import Path

from kn.contracts.diagnostics import ContractError
from kn.contracts.model import canonical
from kn.interchange.ledger.checks import counterpart_resource
from kn.interchange.ledger.errors import LedgerError
from kn.interchange.ledger.keys import operation_key
from kn.interchange.ledger.model import (
    Binding,
    Conflict,
    FieldOwner,
    FieldSync,
    LedgerRows,
    Provenance,
    Receipt,
    ValueHash,
)
from kn.interchange.ledger.refs import binding_key, field_ref, mapped_ref
from kn.interchange.ledger.series import binding_series
from kn.interchange.model import InterchangeContract
from kn.interchange.sync.calls import perform as send
from kn.interchange.sync.calls import started as was_started
from kn.interchange.sync.compare import decide, versions
from kn.interchange.sync.errors import refuse
from kn.interchange.sync.fold import fold
from kn.interchange.sync.journal import Journal
from kn.interchange.sync.model import (
    ACTION_REVIEW,
    Claim,
    Counterpart,
    Decision,
    FieldView,
    Observation,
    StoredClaim,
    Write,
)
from kn.interchange.sync.rows import intent_row

_GONE = "counterpart_missing"
_LOST = canonical({"reason": "counterpart_lost"})


class Session:
    """The sync entry point for one counterpart. Callers supply every timestamp."""

    def __init__(
        self,
        data_dir: Path,
        counterpart_id: str,
        catalog: InterchangeContract,
        provenance: Provenance,
    ) -> None:
        self.journal = Journal(data_dir, counterpart_id)
        self.catalog = catalog
        self.provenance = provenance
        self.counterpart_id = counterpart_id

    def rows(self) -> LedgerRows:
        """The current projection of this counterpart's journal."""
        return fold(self.journal.read())

    def claims(self) -> tuple[StoredClaim, ...]:
        """Counterpart claims in journal order. An echo does not appear."""
        return tuple(
            body
            for kind, body in self.journal.read()
            if kind == "claim" and isinstance(body, StoredClaim)
        )

    def bind(self, binding: Binding) -> None:
        """Record one binding. An object binds once; each series of a subject binds once."""
        self._same_counterpart(binding.counterpart_id)
        spec = self.catalog.classes_by_id.get(binding.class_id)
        _accept(
            [
                *mapped_ref(binding.resource, binding.class_id, self.catalog, ()),
                *binding_series(binding, None if spec is None else spec.kind, ()),
            ]
        )
        with self.journal.locked() as locked:
            current = fold(locked.events).bindings
            if binding in current:
                return
            if _blocked(binding, current):
                raise refuse("duplicate_binding", "keep one active binding")
            locked.append((("binding", binding),))

    def end(self, binding: Binding, at: datetime) -> None:
        """Record that the counterpart no longer has the object of an active binding."""
        self._same_counterpart(binding.counterpart_id)
        with self.journal.locked() as locked:
            if binding.ended_at is not None or binding not in fold(locked.events).bindings:
                raise refuse("reference", "cite an active binding")
            ended = replace(binding, status=_GONE, ended_at=max(at, binding.bound_at))
            locked.append((("binding", ended),))

    def own(self, owner: FieldOwner) -> None:
        """Record the single owner of one field of one resource. A second owner is refused."""
        self._same_counterpart(owner.counterpart_id)
        _accept(
            [
                *counterpart_resource(owner.resource, ("resource",)),
                *field_ref(owner.class_id, owner.field_id, self.catalog, ("field_id",)),
            ]
        )
        with self.journal.locked() as locked:
            current = _owner(fold(locked.events).owners, owner.resource, owner.field_id)
            if current == owner:
                return
            if current is not None:
                raise refuse("ownership", "keep one owner for this field")
            locked.append((("owner", owner),))

    def observe(self, item: Observation) -> Decision:
        """Compare one field, store its sync state, and record a claim only when it is new."""
        self._require_active(item.binding)
        owner = self._owner(item.binding, item.field_id)
        spec = self.catalog.fields_by_id.get(item.field_id)
        decision = decide(
            FieldView(
                field_id=item.field_id,
                owner=owner.owner,
                base=item.base,
                kn=item.kn,
                counterpart=item.counterpart,
                last_write=item.last_write,
                claim_rank=item.claim_rank,
                kn_rank=item.kn_rank,
                value_kind=None if spec is None else spec.value_kind,
                unit=None if spec is None else spec.unit,
                scale=item.counterpart_scale,
            )
        )
        base, kn_value, counterpart = versions(item.base, item.kn, item.counterpart)
        events: list[tuple[str, object]] = [
            ("sync", _sync(item, owner.owner, decision.state, base, kn_value, counterpart))
        ]
        if decision.claim is not None:
            events.append(("claim", _claim(item, decision.claim)))
        if decision.action == ACTION_REVIEW:
            events.append(("conflict", _review(item, self.provenance)))
        self.journal.append(tuple(events))
        return decision

    def perform(self, counterpart: Counterpart, write: Write) -> Receipt:
        """Write one KN-owned field, or recover that write if its intent is already durable."""
        self._require_active(write.binding)
        self._require_writer(write)
        return send(self.journal, self.catalog, self.provenance, counterpart, write)

    def started(self, write: Write) -> bool:
        """True when `perform` would finish this write from its intent and not send it."""
        return was_started(self.journal, self.catalog, self.provenance, write)

    def operation(self, write: Write) -> str:
        """The key of the ledger operation that `perform` records for this write."""
        return operation_key(intent_row(self.catalog, self.provenance, write).operation)

    def _require_active(self, binding: Binding) -> None:
        self._same_counterpart(binding.counterpart_id)
        stored = next(
            (item for item in self.rows().bindings if binding_key(item) == binding_key(binding)),
            None,
        )
        if stored != binding or stored.status != "active":
            raise refuse("reference", "cite an active binding")

    def _require_writer(self, write: Write) -> None:
        owner = self._owner(write.binding, write.field_id)
        if owner.owner != "kn" or write.owner != "kn":
            raise refuse("ownership", "write only a kn-owned field")

    def _owner(self, binding: Binding, field_id: str) -> FieldOwner:
        owner = _owner(self.rows().owners, binding.resource, field_id)
        if owner is None or owner.class_id != binding.class_id:
            raise refuse("ownership", "declare the field owner")
        return owner

    def _same_counterpart(self, counterpart_id: str) -> None:
        if counterpart_id != self.counterpart_id:
            raise refuse("key", "use this counterpart")


def _accept(found: list[ContractError]) -> None:
    """Refuse a row that replay would refuse, before it is in the append-only journal."""
    if found:
        raise LedgerError(found)


def _owner(owners: tuple[FieldOwner, ...], resource: str, field_id: str) -> FieldOwner | None:
    return next(
        (item for item in owners if item.resource == resource and item.field_id == field_id),
        None,
    )


def _blocked(binding: Binding, current: tuple[Binding, ...]) -> bool:
    if binding.ended_at is not None:
        return False
    return any(_same_active(binding, item) for item in current)


def _same_active(binding: Binding, item: Binding) -> bool:
    if item.ended_at is not None or item.counterpart_id != binding.counterpart_id:
        return False
    if item.resource != binding.resource:
        return False
    same_object = item.counterpart_key == binding.counterpart_key
    same_series = item.kn_id == binding.kn_id and item.series == binding.series
    return same_object or same_series


def _sync(
    item: Observation,
    owner: str,
    state: str,
    base: ValueHash,
    kn_value: ValueHash,
    counterpart: ValueHash,
) -> FieldSync:
    binding = item.binding
    return FieldSync(
        counterpart_id=binding.counterpart_id,
        resource=binding.resource,
        class_id=binding.class_id,
        counterpart_key=binding.counterpart_key,
        binding_version=binding.binding_version,
        field_id=item.field_id,
        owner=owner,
        sync_state=state,
        base=base,
        kn=kn_value,
        counterpart=counterpart,
    )


def _claim(item: Observation, claim: Claim) -> StoredClaim:
    binding = item.binding
    return StoredClaim(
        counterpart_id=binding.counterpart_id,
        resource=binding.resource,
        class_id=binding.class_id,
        counterpart_key=binding.counterpart_key,
        binding_version=binding.binding_version,
        field_id=claim.field_id,
        value=claim.value,
        source_rank=claim.source_rank,
        provenance=item.binding.provenance,
    )


def _review(item: Observation, provenance: Provenance) -> Conflict:
    binding = item.binding
    return Conflict(
        kind="review",
        counterpart_id=binding.counterpart_id,
        resource=binding.resource,
        class_id=binding.class_id,
        counterpart_key=binding.counterpart_key,
        field_id=item.field_id,
        kn_id=binding.kn_id,
        binding_version=binding.binding_version,
        other_counterpart_key=None,
        other_binding_version=None,
        opened_at=item.opened_at,
        resolved_at=None,
        plan_version=None,
        detail=_LOST,
        rights=binding.rights,
        provenance=provenance,
    )
