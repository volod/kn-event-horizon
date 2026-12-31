"""Synthetic exchange-ledger rows. Versions are authored; keys are derived at replay."""

from dataclasses import dataclass
from datetime import UTC, datetime

from kn.interchange.ledger.keys import digest, plan_target, value_hash, value_text
from kn.interchange.ledger.model import (
    OBJECT_FIELD,
    Approval,
    Binding,
    Conflict,
    FieldOwner,
    FieldSync,
    LedgerRows,
    Operation,
    Plan,
    Provenance,
    Receipt,
    ValueHash,
    Verification,
)
from kn.interchange.ledger.refs import operation_identity, sync_key
from kn.interchange.model import InterchangeContract
from tests.sample_keys import sample_key

COUNTERPART = "fixture-counterpart"
CLASS_ID = "core.manufacturer_part"
RESOURCE = "manufacturer_part"
# The same KN object is also bound to this resource, under the same counterpart key.
SECOND_RESOURCE = "part"
ACTIVE = "part:1001"
REDIRECTED = "part:1002"
MISSING = "part:1003"
BOUND = datetime(2026, 6, 1, 12, tzinfo=UTC)
ENDED = datetime(2026, 6, 2, 12, tzinfo=UTC)
CREATED = datetime(2026, 6, 3, 12, tzinfo=UTC)
APPROVED_AT = datetime(2026, 6, 3, 13, tzinfo=UTC)
RECORDED = datetime(2026, 6, 3, 14, tzinfo=UTC)
RESOLVED = datetime(2026, 6, 4, 12, tzinfo=UTC)
ORIGIN = "https://example.test/fixture"


@dataclass(frozen=True)
class _Mapped:
    field_id: str
    state: str
    owner: str
    rights: str
    outcome: str | None
    action: str = "update"
    loss: str | None = None
    attribution: str | None = None
    resource: str = RESOURCE


MAPPED = (
    _Mapped("part.mpn", "in_sync", "kn", "permitted", None),
    _Mapped(
        "part.manufacturer",
        "kn_changed",
        "kn",
        "permitted",
        "read_back_equal",
        attribution="external",
    ),
    _Mapped(
        "part.model",
        "kn_changed",
        "kn",
        "permitted",
        "read_back_differs",
        loss="unrepresentable",
    ),
    _Mapped(
        "part.series",
        "counterpart_changed",
        "counterpart",
        "permitted",
        "echo",
        loss="rights_excluded",
        attribution="local",
    ),
    _Mapped("part.gtin", "both_changed", "kn", "permitted", "conflict"),
    _Mapped(
        "part.description_short",
        "in_sync",
        "kn",
        "permitted",
        "skipped",
        action="create",
        loss="verification_unsupported",
    ),
    _Mapped("part.keywords", "counterpart_changed", "counterpart", "restricted", None),
    _Mapped("part.revision", "kn_changed", "kn", "permitted", "resumable"),
    _Mapped(
        "part.mpn",
        "counterpart_changed",
        "counterpart",
        "permitted",
        None,
        resource=SECOND_RESOURCE,
    ),
    _Mapped(
        "part.manufacturer",
        "kn_changed",
        "kn",
        "permitted",
        "read_back_equal",
        resource=SECOND_RESOURCE,
    ),
)


def kn(suffix: str) -> str:
    """A canonical fixture KN ID. The suffix is the last hex digit of the UUIDv7."""
    return f"kn:019b76da-a800-7000-8000-0000000000{suffix}"


def claim(name: str) -> Provenance:
    return Provenance(
        claim_key=sample_key("claim", name),
        origin_uri=ORIGIN,
        fetched_at=BOUND,
        licence="owner",
        record_version="1",
    )


def hashed(version: str, payload: object) -> ValueHash:
    text = value_text(payload)
    return ValueHash(version, value_hash(text), text)


def comparison(field_id: str, state: str) -> tuple[ValueHash, ValueHash, ValueHash]:
    """Base, KN and counterpart versions for one sync state."""
    base = {"field": field_id, "side": "base"}
    kn_value = {"field": field_id, "side": "kn"}
    counterpart = {"field": field_id, "side": "counterpart"}
    if state == "in_sync":
        item = hashed("1", base)
        return item, item, item
    if state == "kn_changed":
        return hashed("1", base), hashed("2", kn_value), hashed("1", base)
    if state == "counterpart_changed":
        return hashed("1", base), hashed("1", base), hashed("2", counterpart)
    return hashed("1", base), hashed("2", kn_value), hashed("3", counterpart)


def representative(catalog: InterchangeContract) -> LedgerRows:
    """One batch covering every status, sync state, outcome and conflict kind."""
    plans = _plans(catalog)
    operations = _operations()
    sync = {sync_key(row): row for row in _sync()}
    receipts = _receipts(catalog)
    return LedgerRows(
        bindings=_bindings(),
        owners=_owners(),
        sync=tuple(sync.values()),
        plans=plans,
        operations=operations,
        approvals=_approvals(plans, operations),
        conflicts=_conflicts(),
        receipts=receipts,
        receipt_sync={operation_identity(row): sync[sync_key(row)] for row in receipts},
    )


def _binding(
    key: str,
    kn_id: str,
    version: str,
    status: str,
    redirect: str,
    redirect_to: str | None,
    ended: datetime | None,
    rights: str,
    name: str,
    resource: str = RESOURCE,
) -> Binding:
    return Binding(
        counterpart_id=COUNTERPART,
        resource=resource,
        class_id=CLASS_ID,
        counterpart_key=key,
        kn_id=kn_id,
        binding_version=version,
        bound_at=BOUND,
        status=status,
        redirect_state=redirect,
        redirect_kn_id=redirect_to,
        ended_at=ended,
        rights=rights,
        provenance=claim(name),
    )


def _bindings() -> tuple[Binding, ...]:
    return (
        _binding(ACTIVE, kn("a1"), "1", "active", "none", None, None, "permitted", "active"),
        _binding(
            REDIRECTED,
            kn("a2"),
            "1",
            "redirected",
            "redirect",
            kn("a4"),
            ENDED,
            "permitted",
            "redirect",
        ),
        _binding(
            MISSING,
            kn("a3"),
            "1",
            "counterpart_missing",
            "none",
            None,
            ENDED,
            "owner_private",
            "missing",
        ),
        _binding(REDIRECTED, kn("a2"), "0", "closed", "none", None, ENDED, "unknown", "closed"),
        _binding(
            ACTIVE,
            kn("a1"),
            "1",
            "active",
            "none",
            None,
            None,
            "permitted",
            "second-resource",
            SECOND_RESOURCE,
        ),
    )


def _owners() -> tuple[FieldOwner, ...]:
    return tuple(
        FieldOwner(COUNTERPART, field.resource, CLASS_ID, field.field_id, field.owner, field.rights)
        for field in MAPPED
    )


def _sync() -> tuple[FieldSync, ...]:
    rows = []
    for field in MAPPED:
        base, kn_value, counterpart = comparison(field.field_id, field.state)
        rows.append(
            FieldSync(
                COUNTERPART,
                field.resource,
                CLASS_ID,
                ACTIVE,
                "1",
                field.field_id,
                field.owner,
                field.state,
                base,
                kn_value,
                counterpart,
            )
        )
    return tuple(rows)


def _operations() -> tuple[Operation, ...]:
    sequences = {"1": 0, "2": 0}
    rows = []
    for field in MAPPED:
        if field.outcome is None:
            continue
        plan_version = "2" if field.outcome == "resumable" else "1"
        sequences[plan_version] += 1
        base, kn_value, _counterpart = comparison(field.field_id, field.state)
        rows.append(
            Operation(
                counterpart_id=COUNTERPART,
                plan_version=plan_version,
                resource=field.resource,
                class_id=CLASS_ID,
                counterpart_key=ACTIVE,
                binding_version="1",
                field_id=field.field_id,
                action=field.action,
                sequence=sequences[plan_version],
                owner=field.owner,
                rights=field.rights,
                before_version=base.version,
                before_hash=base.digest,
                after_version=kn_value.version,
                after_hash=kn_value.digest,
            )
        )
    return tuple(rows)


def _plans(catalog: InterchangeContract) -> tuple[Plan, ...]:
    chosen = (
        ("1", "applied", "permitted"),
        ("2", "approved", "permitted"),
        ("3", "refused", "forbidden"),
        ("4", "drafted", "restricted"),
        ("5", "superseded", "unknown"),
    )
    return tuple(
        Plan(
            counterpart_id=COUNTERPART,
            plan_version=version,
            status=status,
            created_at=CREATED,
            contract_version=catalog.version,
            contract_digest=catalog.digest,
            rights=rights,
            provenance=claim(f"plan-{version}"),
        )
        for version, status, rights in chosen
    )


def _approvals(plans: tuple[Plan, ...], operations: tuple[Operation, ...]) -> tuple[Approval, ...]:
    decisions = {"1": "approved", "2": "approved", "3": "rejected"}
    return tuple(
        Approval(
            counterpart_id=COUNTERPART,
            plan_version=plan.plan_version,
            decision=decisions[plan.plan_version],
            approver="fixture-reviewer",
            approved_at=APPROVED_AT,
            purpose="workflow",
            target_digest=plan_target(plan, operations),
            rights="permitted",
            provenance=claim(f"approval-{plan.plan_version}"),
        )
        for plan in plans
        if plan.plan_version in decisions
    )


def _conflict(
    kind: str,
    key: str,
    field_id: str,
    kn_id: str,
    version: str,
    *,
    other_key: str | None = None,
    other_version: str | None = None,
    resolved: datetime | None = None,
    plan: str | None = None,
    resource: str = RESOURCE,
) -> Conflict:
    return Conflict(
        kind=kind,
        counterpart_id=COUNTERPART,
        resource=resource,
        class_id=CLASS_ID,
        counterpart_key=key,
        field_id=field_id,
        kn_id=kn_id,
        binding_version=version,
        other_counterpart_key=other_key,
        other_binding_version=other_version,
        opened_at=BOUND,
        resolved_at=resolved,
        plan_version=plan,
        detail=value_text({}),
        rights="permitted",
        provenance=claim(f"conflict-{resource}-{kind}"),
    )


def _conflicts() -> tuple[Conflict, ...]:
    return (
        _conflict(
            "duplicate_binding",
            REDIRECTED,
            OBJECT_FIELD,
            kn("a2"),
            "1",
            other_key=REDIRECTED,
            other_version="0",
            plan="1",
        ),
        _conflict("counterpart_missing", MISSING, OBJECT_FIELD, kn("a3"), "1"),
        _conflict(
            "version_mismatch",
            ACTIVE,
            "part.gtin",
            kn("a1"),
            "1",
            resolved=RESOLVED,
            plan="1",
        ),
        _conflict("ownership", ACTIVE, "part.keywords", kn("a1"), "1"),
        _conflict("review", ACTIVE, "part.manufacturer", kn("a1"), "1", plan="2"),
        _conflict("review", ACTIVE, "part.manufacturer", kn("a1"), "1", resource=SECOND_RESOURCE),
    )


def _observed(
    field: _Mapped, kn_value: ValueHash, counterpart: ValueHash
) -> tuple[ValueHash | None, ValueHash | None]:
    if field.outcome in {None, "resumable", "skipped"}:
        return None, None
    if field.outcome == "conflict":
        return None, counterpart
    if field.outcome == "read_back_differs":
        return kn_value, hashed("9", {"field": field.field_id, "side": "read"})
    return kn_value, kn_value


def _receipts(catalog: InterchangeContract) -> tuple[Receipt, ...]:
    rows = []
    for field in MAPPED:
        if field.outcome in {None, "resumable"}:
            continue
        base, kn_value, counterpart = comparison(field.field_id, field.state)
        written, read_back = _observed(field, kn_value, counterpart)
        conflict = field.outcome == "conflict"
        rows.append(
            Receipt(
                counterpart_id=COUNTERPART,
                plan_version="1",
                resource=field.resource,
                class_id=CLASS_ID,
                counterpart_key=ACTIVE,
                binding_version="1",
                field_id=field.field_id,
                owner=field.owner,
                action=field.action,
                outcome=field.outcome or "",
                sync_state=field.state,
                base=base,
                kn=kn_value,
                counterpart=counterpart,
                written=written,
                read_back=read_back,
                recorded_at=RECORDED,
                rights=field.rights,
                contract_version=catalog.version,
                contract_digest=catalog.digest,
                provenance=claim(f"receipt-{field.resource}-{field.field_id}"),
                verification=_verification(field),
                loss_kind=field.loss,
                conflict_kind="version_mismatch" if conflict else None,
                conflict_field_id=field.field_id if conflict else None,
                conflict_opened_at=BOUND if conflict else None,
            )
        )
    return tuple(rows)


def _verification(field: _Mapped) -> Verification | None:
    if field.attribution is None:
        return None
    return Verification(
        ref=digest({"review": field.field_id}),
        purpose="workflow",
        attribution=field.attribution,
    )
