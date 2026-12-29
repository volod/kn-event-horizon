"""Outbound receipts for `kn lineage`, read from the exchange journals."""

from collections.abc import Collection, Mapping, Sequence
from pathlib import Path

from kn.evidence.lineage import instant
from kn.evidence.ranking import Audience
from kn.interchange.ledger.keys import operation_key, receipt_id
from kn.interchange.ledger.model import Binding, LedgerRows, Operation, Receipt
from kn.interchange.ledger.refs import binding_key, operation_identity
from kn.interchange.sync.fold import fold
from kn.interchange.sync.journal import exchange_journals

_LANDED = "read_back_equal"
_INVALID = "invalid exchange ledger; restore before appending"


type FieldTarget = tuple[str, str, str]


def latest_writes(rows: LedgerRows) -> dict[FieldTarget, Receipt]:
    """The receipt of the last KN write of each field, by resource, counterpart key and field."""
    return {
        (item.resource, item.counterpart_key, item.field_id): item
        for item in rows.receipts
        if item.written is not None
    }


def arrived(receipt: Receipt) -> bool:
    """Whether the read-back shows more than the value that the write was to replace."""
    unchanged = receipt.read_back is None or receipt.read_back.value == receipt.base.value
    return receipt.outcome == _LANDED or not unchanged


def receipt_reference(receipt: Receipt) -> str:
    """The key of a receipt, from the operation that it names."""
    return receipt_id(receipt, operation_key(receipt))


def visible_receipts(data_dir: Path, kn_ids: Collection[str]) -> list[dict[str, object]]:
    """Receipts whose binding KN ID is in `kn_ids`, ordered by time then id."""
    wanted = set(kn_ids)
    found: list[dict[str, object]] = []
    for journal in exchange_journals(data_dir):
        folded = fold(journal.read())
        bindings = {binding_key(item): item for item in folded.bindings}
        operations = {operation_identity(item): item for item in folded.operations}
        found.extend(_rows(folded.receipts, bindings, operations, wanted))
    found.sort(key=lambda row: (str(row["recorded_at"]), str(row["receipt_id"])))
    return found


def select_receipts(
    rows: Sequence[Mapping[str, object]], field_id: str | None, audience: Audience
) -> tuple[list[dict[str, object]], int]:
    """The receipts this audience may see, and how many others were withheld."""
    shown: list[dict[str, object]] = []
    withheld = 0
    for row in rows:
        if field_id is not None and row.get("field_id") != field_id:
            continue
        rights = row.get("rights")
        if not isinstance(rights, str) or not audience.permits(rights):
            withheld += 1
            continue
        shown.append(dict(row))
    return shown, withheld


def _rows(
    receipts: tuple[Receipt, ...],
    bindings: Mapping[tuple[str, str, str, str], Binding],
    operations: Mapping[tuple[str, str, str, str, str, str], Operation],
    wanted: set[str],
) -> list[dict[str, object]]:
    found = []
    for receipt in receipts:
        binding = bindings.get(binding_key(receipt))
        operation = operations.get(operation_identity(receipt))
        if binding is None or operation is None:
            raise ValueError(_INVALID)
        if binding.kn_id in wanted:
            found.append(_row(receipt, binding, operation))
    return found


def _row(receipt: Receipt, binding: Binding, operation: Operation) -> dict[str, object]:
    written = None if receipt.written is None else receipt.written.value
    read_back = None if receipt.read_back is None else receipt.read_back.value
    return {
        "action": receipt.action,
        "binding_version": receipt.binding_version,
        "class_id": receipt.class_id,
        "counterpart_id": receipt.counterpart_id,
        "counterpart_key": receipt.counterpart_key,
        "field_id": receipt.field_id,
        "kn_id": binding.kn_id,
        "outcome": receipt.outcome,
        "read_back_value": read_back,
        "receipt_id": receipt_id(receipt, operation_key(operation)),
        "recorded_at": instant(receipt.recorded_at),
        "resource": receipt.resource,
        "rights": receipt.rights,
        "sync_state": receipt.sync_state,
        "written_value": written,
    }
