"""The identity role of each key, digest and identifier column of the space contract."""

from typing import Any

from kn.domains.space.model import Field, Table
from kn.domains.space.schema import CONTRACT_ID
from kn.keys.kinds import RECIPES

_KN_ID = "kn_id"
_DERIVED = {item.table: item.label for item in RECIPES if item.table is not None}
_COMMON: dict[str, dict[str, Any]] = {
    "fact_digest": {"role": "version_digest"},
    "claim_id": {"role": "content_key", "kinds": ["claim"], "unlinked": "other_contract"},
    "evidence_id": {"role": "content_key", "kinds": ["evidence"], "unlinked": "other_contract"},
    "source_version_id": {"role": "event_identity", "unlinked": "other_contract"},
    "source_id": {"role": "logical_id"},
    "path_id": {"role": "logical_id"},
    "role": {"role": "logical_id"},
    "rf_band": {"role": "logical_id"},
    "service_tag": {"role": "logical_id"},
}
# Identifiers that the source assigns. KN stores them as stated.
_NATIVE = frozenset(
    {
        "alias",
        "catalog_id",
        "cospar_id",
        "filing_id",
        "legal_id_value",
        "message_id",
        "model_or_mpn",
        "native_event_id",
        "native_program_id",
        "native_shell_id",
        "native_system_id",
        "norad_id",
        "value",
    }
)


def is_reference(field: Field) -> bool:
    """Whether a column names another object."""
    return field.name.endswith(f"_{_KN_ID}")


def identity(table: Table, field: Field) -> dict[str, Any] | None:
    """The `kn.key` value of a column, or None when the column names nothing."""
    if field.logical != "string" or field.enum or field.partial_date or field.spatial:
        return None
    keys = [item.name for item in table.fields if item.pk]
    kind = _DERIVED.get(f"{CONTRACT_ID}/{table.name}")
    if kind is not None and keys == [field.name]:
        return {"role": "content_key", "kinds": [kind]}
    if field.name == _KN_ID or is_reference(field):
        owned = keys == [field.name]
        return {"role": "opaque_id"} if owned else {"role": "opaque_id", "unlinked": "projection"}
    if field.name in _NATIVE:
        return {"role": "native_id"}
    return _COMMON.get(field.name)
