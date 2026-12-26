"""Representative canonical space rows. Values are fixtures, never product claims."""

from collections.abc import Callable
from decimal import Decimal
from functools import cache
from typing import Any

from kn.contracts.physical import extensions
from kn.contracts.row_keys import row_key
from kn.domains.space.bands import ieee_band
from kn.domains.space.contract import space_contract
from kn.domains.space.fixture_data import ARCHIVE_RECORD, DIGEST, SPECIAL, T0, object_id, reference
from kn.domains.space.model import Field
from kn.domains.space.schema import TABLES, Table
from kn.evidence.model import Claim, Evidence
from kn.evidence.values import Missing
from kn.identity.model import SourceKey
from kn.keys.forms import KIND_ROLES
from kn.keys.recipe import STAGED_FETCH
from kn.keys.registry import derive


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
    return [(name, _keyed(name, row)) for name, row in rows]


def _keyed(table: str, row: dict[str, Any]) -> dict[str, Any]:
    """The row under the key that its own content derives."""
    contract = space_contract()
    for field in contract.table(table).fields:
        declared = extensions(field).get("key", {})
        if field.primary_key and declared.get("role") in KIND_ROLES:
            row = {**row, field.name: row_key(contract, declared["kinds"][0], row)}
    return row


@cache
def _claim(table: str) -> Claim:
    """The claim behind the observation of one table."""
    source = f"fixture:{table}"
    fetch = derive(STAGED_FETCH, {"snapshot": DIGEST}).text
    evidence = Evidence(
        source_id=source,
        fetch_id=fetch,
        archive_record_id=ARCHIVE_RECORD,
        origin_uri="https://example.org/fixture.json",
        fetched_at=T0,
        locator_kind="json_pointer",
        locator=f"/{table}",
        rights="license:fixture-open",
        code_digest=DIGEST,
        contract_digest=DIGEST,
        recorded_at=T0,
    )
    return Claim(
        kn_id=object_id("spacecraft"),
        field_id=f"space.{table}",
        source_id=source,
        record_id=SourceKey(source=source, key=table).record_id,
        source_version_id=DIGEST,
        change_kind="added",
        evidence=evidence,
        original_value="",
        value=Missing(reason="not_disclosed"),
        assertion_type="declared",
        evidence_class="primary",
        observed_at=T0,
        recorded_at=T0,
    )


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
    if field.logical in _SCALARS:
        return _SCALARS[field.logical]
    if name in _LINEAGE:
        return _LINEAGE[name](_claim(table.name))
    if name == "assertion_type":
        return "declared"
    if name == "missing_reason":
        return None
    if field.enum:
        return field.enum[0]
    if field.partial_date:
        return "2026-01-15"
    return f"{table.name}-{name}"


_SCALARS = {"integer": 1, "number": Decimal("1"), "boolean": False}
_LINEAGE: dict[str, Callable[[Claim], str]] = {
    "fact_digest": lambda _: DIGEST,
    "source_id": lambda claim: claim.source_id,
    "source_version_id": lambda claim: claim.source_version_id,
    "evidence_id": lambda claim: claim.evidence.key,
    "claim_id": lambda claim: claim.key,
}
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
