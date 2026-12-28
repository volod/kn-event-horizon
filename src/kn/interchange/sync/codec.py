"""JSON codec for ledger rows and sync events. Datetimes use the lineage instant form."""

import json
import types
from dataclasses import fields, is_dataclass
from datetime import datetime
from typing import Union, get_args, get_origin

from kn.contracts.model import canonical
from kn.evidence.lineage import instant
from kn.instants import utc
from kn.interchange.ledger.model import (
    Approval,
    Binding,
    Conflict,
    FieldOwner,
    FieldSync,
    Operation,
    Plan,
    Provenance,
    Receipt,
    ValueHash,
    Verification,
)
from kn.interchange.sync.model import Intent, OpenedConflict, StoredClaim
from kn.keys.typed import CITED_FORM, RECEIPT_FORM

_INVALID = "invalid exchange ledger; restore before appending"
_UNIONS = (Union, types.UnionType)
TYPES: dict[str, type[object]] = {
    "approval": Approval,
    "binding": Binding,
    "claim": StoredClaim,
    "conflict": Conflict,
    "intent": Intent,
    "opened": OpenedConflict,
    "operation": Operation,
    "owner": FieldOwner,
    "plan": Plan,
    "receipt": Receipt,
    "sync": FieldSync,
}


def encode(kind: str, body: object) -> str:
    """One canonical journal line. The kind selects the body type on read."""
    return canonical({"body": dump(body), "kind": kind})


def decode(line: str) -> tuple[str, object]:
    """One event, or the invalid-ledger error when the line is not a known body."""
    try:
        parsed = json.loads(line)
    except json.JSONDecodeError:
        raise ValueError(_INVALID) from None
    if not isinstance(parsed, dict) or set(parsed) != {"body", "kind"}:
        raise ValueError(_INVALID)
    kind = parsed["kind"]
    body = parsed["body"]
    if not isinstance(kind, str) or kind not in TYPES or not isinstance(body, dict):
        raise ValueError(_INVALID)
    return kind, load_into(TYPES[kind], body)


def dump(value: object) -> object:
    """Dataclasses become JSON objects. Instants become UTC strings."""
    if is_dataclass(value) and not isinstance(value, type):
        return {item.name: dump(getattr(value, item.name)) for item in fields(value)}
    if isinstance(value, datetime):
        return instant(value)
    return value


# Facts added after the first journals. An older line that omits one means the default.
_ADDED: dict[type[object], dict[str, object]] = {
    Binding: {"series": ""},
    Intent: {"scale": None},
}


def load_into(cls: type[object], data: dict[str, object]) -> object:
    """Rebuild one dataclass. A missing or extra field refuses the journal.

    A binding line written before observation series existed omits `series` and is an object
    binding. An intent written before the counterpart scale existed omits `scale`.
    """
    if not is_dataclass(cls):
        raise ValueError(_INVALID)
    expected = {item.name for item in fields(cls)}
    filled = dict(data)
    for name, default in _ADDED.get(cls, {}).items():
        filled.setdefault(name, default)
    if set(filled) != expected:
        raise ValueError(_INVALID)
    values = {item.name: _coerce(item.type, filled[item.name]) for item in fields(cls)}
    if cls is Provenance:
        CITED_FORM.check(str(values["claim_key"]))
    if cls is OpenedConflict and values["last_receipt"] is not None:
        RECEIPT_FORM.check(str(values["last_receipt"]))
    return cls(**values)


def _coerce(annotation: object, value: object) -> object:
    if value is None:
        if _allows_none(annotation):
            return None
        raise ValueError(_INVALID)
    target = _unwrap(annotation)
    if target is datetime:
        if not isinstance(value, str):
            raise ValueError(_INVALID)
        return utc(value)
    if target in {Provenance, Verification, ValueHash} or (
        isinstance(target, type) and is_dataclass(target)
    ):
        if not isinstance(value, dict):
            raise ValueError(_INVALID)
        return load_into(target, value)
    if target is str and not isinstance(value, str):
        raise ValueError(_INVALID)
    _require_int(target, value)
    return value


def _require_int(target: object, value: object) -> None:
    if target is int and (isinstance(value, bool) or not isinstance(value, int)):
        raise ValueError(_INVALID)


def _allows_none(annotation: object) -> bool:
    if annotation is type(None):
        return True
    origin = get_origin(annotation)
    return origin in _UNIONS and type(None) in get_args(annotation)


def _unwrap(annotation: object) -> object:
    origin = get_origin(annotation)
    if origin not in _UNIONS:
        return annotation
    args = [item for item in get_args(annotation) if item is not type(None)]
    if len(args) != 1:
        raise ValueError(_INVALID)
    return args[0]
