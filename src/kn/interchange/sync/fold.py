"""Fold an append-only journal into the current ledger rows.

The file keeps every line. The projection keeps the latest row for each natural key.
Claims, call intents and opened conflicts stay in the file; they are not interchange tables.
"""

from collections.abc import Sequence

from kn.interchange.ledger.model import (
    Approval,
    Binding,
    Conflict,
    FieldOwner,
    FieldSync,
    LedgerRows,
    Operation,
    Plan,
    Receipt,
)
from kn.interchange.ledger.refs import binding_key, operation_identity, sync_key
from kn.interchange.sync.journal import Event

_LEDGER = frozenset(
    {"approval", "binding", "conflict", "operation", "owner", "plan", "receipt", "sync"}
)

_FILE_ONLY = frozenset({"claim", "intent", "opened"})


def fold(events: Sequence[Event]) -> LedgerRows:
    """Latest row per key, in the order each key was last written."""
    buckets: dict[str, dict[object, object]] = {kind: {} for kind in sorted(_LEDGER)}
    for kind, body in events:
        if kind not in _LEDGER:
            if kind not in _FILE_ONLY:
                raise ValueError("invalid exchange ledger; restore before appending")
            continue
        key = _key(kind, body)
        buckets[kind].pop(key, None)
        buckets[kind][key] = body
    return LedgerRows(
        bindings=_rows(buckets["binding"], Binding),
        owners=_rows(buckets["owner"], FieldOwner),
        sync=_rows(buckets["sync"], FieldSync),
        plans=_rows(buckets["plan"], Plan),
        operations=_rows(buckets["operation"], Operation),
        approvals=_rows(buckets["approval"], Approval),
        conflicts=_rows(buckets["conflict"], Conflict),
        receipts=_rows(buckets["receipt"], Receipt),
    )


def _rows[T](bucket: dict[object, object], cls: type[T]) -> tuple[T, ...]:
    return tuple(item for item in bucket.values() if isinstance(item, cls))


def _key(kind: str, body: object) -> object:
    if isinstance(body, Binding):
        return binding_key(body)
    if isinstance(body, FieldOwner):
        return (body.counterpart_id, body.resource, body.field_id)
    if isinstance(body, FieldSync):
        return sync_key(body)
    if isinstance(body, Plan | Approval):
        return (body.counterpart_id, body.plan_version)
    if isinstance(body, Operation | Receipt):
        return operation_identity(body)
    if isinstance(body, Conflict):
        return (
            body.kind,
            body.counterpart_id,
            body.resource,
            body.counterpart_key,
            body.field_id,
            body.opened_at.isoformat(),
        )
    raise ValueError("invalid exchange ledger; restore before appending")
