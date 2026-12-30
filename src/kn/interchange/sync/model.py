"""Sync decisions and the counterpart call boundary. No adapter lives here."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from kn.interchange.ledger.model import (
    Binding,
    Operation,
    Provenance,
    ValueHash,
)

ACTION_NONE = "none"
ACTION_UPDATE = "update"
ACTION_CLAIM = "claim"
ACTION_REVIEW = "review"
# The directory under DATA_DIR that holds one directory for each counterpart.
EXCHANGE = "exchange"
JOURNAL_NAME = "ledger-v1.jsonl"


@dataclass(frozen=True)
class FieldView:
    """One field at the moment of comparison. Values are canonicalized by `decide`.

    `value_kind` and `unit` come from the interchange catalog, and `scale` is the number of
    decimal places the counterpart stores. They decide which representations are an echo.
    """

    field_id: str
    owner: str
    base: object
    kn: object
    counterpart: object
    last_write: object | None
    claim_rank: str
    kn_rank: str
    value_kind: str | None = None
    unit: str | None = None
    scale: int | None = None


@dataclass(frozen=True)
class Claim:
    """A counterpart value that is not an echo of KN's last write."""

    field_id: str
    value: str
    source_rank: str


@dataclass(frozen=True)
class Decision:
    """The action for one field. `write` is true only for a KN-owned `kn_changed` field."""

    state: str
    action: str
    claim: Claim | None
    echo: bool
    write: bool


@dataclass(frozen=True)
class StoredClaim:
    """The durable journal copy of a counterpart claim. It is not an evidence row."""

    counterpart_id: str
    resource: str
    class_id: str
    counterpart_key: str
    binding_version: str
    field_id: str
    value: str
    source_rank: str
    provenance: Provenance


@dataclass(frozen=True)
class OpenedConflict:
    """The durable journal copy of a conflict that a reviewer decides. It is not a ledger row.

    The values are canonical JSON text. `last_receipt` is the receipt of the last KN write of the
    field, or None. A rebuild opens the review item again from this line, at the same time.
    """

    kind: str
    reason_code: str
    counterpart_id: str
    resource: str
    counterpart_key: str
    series: str
    kn_id: str
    field_id: str
    kn_value: str
    counterpart_value: str
    last_receipt: str | None
    opened_at: datetime


@dataclass(frozen=True)
class Observation:
    """Values read for one bound field. The declared owner supplies field ownership.

    `counterpart_scale` is the number of decimal places the counterpart stores for this field,
    as its adapter profile declares. A number rounded to that scale is an echo.
    """

    binding: Binding
    field_id: str
    base: object
    kn: object
    counterpart: object
    last_write: object | None
    claim_rank: str
    kn_rank: str
    opened_at: datetime
    counterpart_scale: int | None = None


@dataclass(frozen=True)
class Write:
    """One approved field update. `after` is the value KN sends."""

    binding: Binding
    field_id: str
    owner: str
    base: ValueHash
    after: ValueHash
    recorded_at: datetime
    rights: str
    # Decimal places the counterpart stores. Read-back treats that scale as equal.
    scale: int | None = None
    # The receipt of the field's last write when this one was planned. The same change planned
    # after another write is another operation, so it is sent and not taken for the earlier one.
    last_receipt: str | None = None


@dataclass(frozen=True)
class Intent:
    """A call that was about to start. Recovery reads; it does not send this again."""

    operation: Operation
    base: ValueHash
    kn: ValueHash
    intended: ValueHash
    provenance: Provenance
    rights: str
    contract_version: str
    contract_digest: str
    recorded_at: datetime
    scale: int | None = None


class Counterpart(Protocol):
    """A test double or a later adapter. `value` is canonical JSON text.

    `resource` is the counterpart's own resource name from the binding.
    """

    def write(self, resource: str, key: str, field_id: str, value: str) -> None:
        """Send one field value."""

    def read(self, resource: str, key: str, field_id: str) -> str:
        """Return the counterpart's current JSON value."""
