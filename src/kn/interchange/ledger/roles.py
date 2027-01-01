"""The identity role of each key, digest and identifier column of the exchange ledger."""

from typing import Any, Final

from kn.contracts.key_roles import KEY, stored_type

# Rows cite the record that a counterpart value came from: a claim, or where none exists yet a
# source record, a counterpart object or a plan. No single table holds all of them.
_CITED: Final = {
    "role": "content_key",
    "kinds": ["claim", "srcrecord", "xobject", "xplan"],
    "unlinked": "other_producer",
}
_KN_OBJECT: Final = {"role": "opaque_id", "unlinked": "other_contract"}
_LOGICAL: Final = {"role": "logical_id"}
_NATIVE: Final = {"role": "native_id"}
_VALUE: Final = {"role": "version_digest"}
_ROLES: Final[dict[str, dict[str, Any]]] = {
    "binding_id": {"role": "content_key", "kinds": ["xbinding"]},
    "other_binding_id": {"role": "content_key", "kinds": ["xbinding"]},
    "plan_id": {"role": "operation_key", "kinds": ["xplan"]},
    "plan_operations.idempotency_key": {"role": "operation_key", "kinds": ["xoperation"]},
    "receipts.idempotency_key": {"role": "operation_key", "kinds": ["xoperation"]},
    "plans.idempotency_key": {"role": "operation_key", "kinds": ["xplan"]},
    "approval_id": {"role": "content_key", "kinds": ["xapproval"]},
    "conflict_id": {"role": "content_key", "kinds": ["xconflict"]},
    "receipt_id": {"role": "content_key", "kinds": ["xreceipt"]},
    "claim_key": _CITED,
    "kn_id": _KN_OBJECT,
    "redirect_kn_id": _KN_OBJECT,
    "counterpart_id": _LOGICAL,
    "class_id": _LOGICAL,
    "field_id": _LOGICAL,
    "approver": _LOGICAL,
    "resource": _NATIVE,
    "counterpart_key": _NATIVE,
    "template_key": _NATIVE,
    # A binding of an object has an empty series, a template the ID of its field, and an observation
    # the SHA-256 of its conditions. A cited version is one of its source or the digest of a capture.
    "series": _LOGICAL,
    "record_version": _NATIVE,
    "base_hash": _VALUE,
    "kn_hash": _VALUE,
    "counterpart_hash": _VALUE,
    "before_hash": _VALUE,
    "after_hash": _VALUE,
    "written_hash": _VALUE,
    "read_back_hash": _VALUE,
    "target_digest": {"role": "integrity_digest"},
    "contract_digest": {"role": "integrity_digest"},
    "verification_ref": {"role": "event_identity", "unlinked": "other_contract"},
}
# The value of a mapped field is one JSON scalar or a set of conditions. A reference field, such as the
# manufacturer of a part, holds a KN ID. The detail of a conflict only names its reason.
_VALUE_KEYS: Final = [{"path": "", "role": "opaque_id"}]
_DOCUMENTS: Final[dict[str, list[dict[str, Any]]]] = {
    "base_value": _VALUE_KEYS,
    "kn_value": _VALUE_KEYS,
    "counterpart_value": _VALUE_KEYS,
    "written_value": _VALUE_KEYS,
    "read_back_value": _VALUE_KEYS,
    "detail_json": [],
}


def identity(table: str, name: str) -> list[dict[str, Any]]:
    """The properties that declare the identity of a column; none when it names nothing."""
    if name in _DOCUMENTS:
        return [{"property": "kn.nestedKeys", "value": [dict(item) for item in _DOCUMENTS[name]]}]
    role = _ROLES.get(f"{table}.{name}", _ROLES.get(name))
    return [] if role is None else [{"property": "kn.key", "value": dict(role)}]


def native_type(declared: list[dict[str, Any]]) -> dict[str, str]:
    """The `physicalType` entry of a column that holds a key or a digest."""
    role = next((item["value"]["role"] for item in declared if item["property"] == KEY), "")
    stored = stored_type(role)
    return {} if stored is None else {"physicalType": stored}
