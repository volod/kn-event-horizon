"""Row shapes for the exchange ledger. Ids and hashes are derived, not authored.

`resource` is the counterpart's own resource name, such as `manufacturer_part`, and is part of
every key. `class_id` is the interchange class of the bound KN object. It is in no key, because
the binding and the field ID already decide it. `series` is empty for an object, the condition
digest or field of an observation, and the attribute field of a template that has no KN ID.
`claim_key` is the key of a claim or, where no claim exists, of what the value came from.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from kn.interchange.model import ATTRIBUTIONS, EXPORT_POLICIES, PURPOSES

BINDING_STATUSES = ("active", "redirected", "counterpart_missing", "closed")
REDIRECT_STATES = ("none", "redirect")
OWNERS = ("kn", "counterpart")
SYNC_STATES = ("in_sync", "kn_changed", "counterpart_changed", "both_changed")
PLAN_STATUSES = ("drafted", "approved", "applied", "refused", "superseded")
ACTIONS = ("create", "update")
APPROVAL_DECISIONS = ("approved", "rejected")
RECEIPT_OUTCOMES = ("read_back_equal", "read_back_differs", "echo", "conflict", "skipped")
CONFLICT_KINDS = (
    "duplicate_binding",
    "version_mismatch",
    "ownership",
    "counterpart_missing",
    "review",
)
LOSS_KINDS = ("rights_excluded", "unrepresentable", "verification_unsupported")
# A conflict that names the whole binding uses this token instead of a field ID.
OBJECT_FIELD = "binding"
OBJECT_CONFLICTS = frozenset({"duplicate_binding", "counterpart_missing", "review"})


@dataclass(frozen=True)
class Provenance:
    """Claim key, redacted origin, fetch time, licence and record version."""

    claim_key: str
    origin_uri: str
    fetched_at: datetime
    licence: str
    record_version: str


@dataclass(frozen=True)
class Verification:
    """A reference to a review. External attribution does not create local acceptance."""

    ref: str
    purpose: str
    attribution: str


@dataclass(frozen=True)
class ValueHash:
    """One comparison version, its SHA-256, and the canonical JSON value."""

    version: str
    digest: str
    value: str


@dataclass(frozen=True)
class Binding:
    counterpart_id: str
    resource: str
    class_id: str
    counterpart_key: str
    kn_id: str | None
    binding_version: str
    bound_at: datetime
    status: str
    redirect_state: str
    redirect_kn_id: str | None
    ended_at: datetime | None
    rights: str
    provenance: Provenance
    series: str = ""
    # The counterpart key of the template that KN gave to an observation, if it has one.
    template_key: str | None = None

    @property
    def subject(self) -> str:
        """The KN ID for a lookup, or empty text for a parameter template."""
        return self.kn_id or ""


@dataclass(frozen=True)
class FieldOwner:
    counterpart_id: str
    resource: str
    class_id: str
    field_id: str
    owner: str
    rights: str


@dataclass(frozen=True)
class FieldSync:
    counterpart_id: str
    resource: str
    class_id: str
    counterpart_key: str
    binding_version: str
    field_id: str
    owner: str
    sync_state: str
    base: ValueHash
    kn: ValueHash
    counterpart: ValueHash


@dataclass(frozen=True)
class Plan:
    counterpart_id: str
    plan_version: str
    status: str
    created_at: datetime
    contract_version: str
    contract_digest: str
    rights: str
    provenance: Provenance


@dataclass(frozen=True)
class Operation:
    counterpart_id: str
    plan_version: str
    resource: str
    class_id: str
    counterpart_key: str
    binding_version: str
    field_id: str
    action: str
    sequence: int
    owner: str
    rights: str
    before_version: str
    before_hash: str
    after_version: str
    after_hash: str


@dataclass(frozen=True)
class Approval:
    counterpart_id: str
    plan_version: str
    decision: str
    approver: str
    approved_at: datetime
    purpose: str
    target_digest: str
    rights: str
    provenance: Provenance


@dataclass(frozen=True)
class Conflict:
    kind: str
    counterpart_id: str
    resource: str
    class_id: str
    counterpart_key: str
    field_id: str
    kn_id: str | None
    binding_version: str
    other_counterpart_key: str | None
    other_binding_version: str | None
    opened_at: datetime
    resolved_at: datetime | None
    plan_version: str | None
    detail: str
    rights: str
    provenance: Provenance


@dataclass(frozen=True)
class Receipt:
    """One outbound receipt. Later apply and read-back fill these columns."""

    counterpart_id: str
    plan_version: str
    resource: str
    class_id: str
    counterpart_key: str
    binding_version: str
    field_id: str
    owner: str
    action: str
    outcome: str
    sync_state: str
    base: ValueHash
    kn: ValueHash
    counterpart: ValueHash
    written: ValueHash | None
    read_back: ValueHash | None
    recorded_at: datetime
    rights: str
    contract_version: str
    contract_digest: str
    provenance: Provenance
    verification: Verification | None
    loss_kind: str | None
    conflict_kind: str | None
    conflict_field_id: str | None
    conflict_opened_at: datetime | None


@dataclass(frozen=True)
class LedgerRows:
    """One batch. Replay orders rows by primary key.

    `sync` holds the current row of each field. `receipt_sync` holds the row that was current when a
    receipt was recorded, by the identity of its operation.
    """

    bindings: tuple[Binding, ...]
    owners: tuple[FieldOwner, ...]
    sync: tuple[FieldSync, ...]
    plans: tuple[Plan, ...]
    operations: tuple[Operation, ...]
    approvals: tuple[Approval, ...]
    conflicts: tuple[Conflict, ...]
    receipts: tuple[Receipt, ...]
    receipt_sync: Mapping[tuple[str, str, str, str, str, str], FieldSync]


RIGHTS = EXPORT_POLICIES
VERIFICATION_PURPOSES = PURPOSES
VERIFICATION_ATTRIBUTIONS = ATTRIBUTIONS
