"""Representative canonical space rows. Values are fixtures, never product claims."""

from decimal import Decimal
from typing import Any

from kn.domains.space.bands import ieee_band
from kn.domains.space.fixture_data import DIGEST, SPECIAL, T0, object_id, reference
from kn.domains.space.model import Field
from kn.domains.space.schema import TABLES, Table


def one_of_each() -> list[tuple[str, dict[str, Any]]]:
    """One representative row of every canonical space table."""
    rows = [_row(table) for table in TABLES]
    band, method = ieee_band(
        medium="radio",
        low_hz=Decimal("14000000000"),
        high_hz=Decimal("14500000000"),
        designation="Ku",
    )
    assignment = dict(rows[[name for name, _ in rows].index("system_band_assignment")][1])
    assignment["ieee_band"] = band
    assignment["ieee_band_method"] = method
    rows[[name for name, _ in rows].index("system_band_assignment")] = (
        "system_band_assignment",
        assignment,
    )
    return rows


def _row(table: Table) -> tuple[str, dict[str, Any]]:
    values = {field.name: _value(table, field) for field in table.fields}
    values.update(SPECIAL.get(table.name, {}))
    return table.name, values


def _value(table: Table, field: Field) -> Any:
    name = field.name
    if name == "kn_id":
        return object_id(table.name)
    if name.endswith("_kn_id") or name in {"subject_kn_id", "system_kn_id", "plan_kn_id"}:
        return reference(name)
    if field.logical == "timestamp":
        return T0
    if not field.required and name not in _REQUIRED_OPTIONAL:
        return _optional(table.name, name)
    if field.logical == "integer":
        return 1
    if field.logical == "number":
        return Decimal("1")
    if field.logical == "boolean":
        return False
    if name == "fact_digest":
        return DIGEST
    if name in {"source_id", "source_version_id", "evidence_id", "claim_id"}:
        return f"fixture:{table.name}:{name}"
    if name == "assertion_type":
        return "declared"
    if name == "missing_reason":
        return None
    if field.enum:
        return field.enum[0]
    if field.partial_date:
        return "2026-01-15"
    return f"{table.name}-{name}"


_REQUIRED_OPTIONAL = {
    "ieee_band",
    "ieee_band_method",
    "coverage_kind",
    "availability_status",
    "stage",
    "basis",
    "kind",
    "medium",
    "role",
    "status",
    "gap",
}


def _optional(_table: str, name: str) -> Any:
    if name == "geometry":
        return None
    if name in {"frequency_low_hz", "frequency_high_hz"}:
        return Decimal("14000000000") if name.endswith("low_hz") else Decimal("14500000000")
    if name == "band_concept":
        return "Ku"
    if name == "use_qualifier":
        return None
    return None
