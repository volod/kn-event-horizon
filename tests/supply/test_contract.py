"""The supply storage contract fixes the matrix: one column, type, unit and policy per field."""

import dataclasses
import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, get_args

import pytest
from jsonschema import Draft202012Validator

from kn.contracts.model import Contract
from kn.contracts.physical import extensions
from kn.contracts.registry import registered_contracts
from kn.evidence.vocabulary import AssertionType, MissingReason
from kn.supply import declarations, objects, observations, parameters
from kn.supply.contract import (
    CONTRACT_ID,
    binding_problems,
    columns,
    extension_problems,
    policies,
    supply_contract,
)
from tests.supply.coverage_support import ROOT, matrix
from tests.supply.fixtures import one_of_each

GENERATED = ROOT / "generated/contracts" / CONTRACT_ID / "jsonschema"
VOCABULARIES: list[tuple[str, Any]] = [
    ("price.customer_class", observations.CustomerClass),
    ("stock.kind", observations.StockKind),
    ("media.kind", observations.MediaKind),
    ("substitute.declared_by", observations.DeclaredBy),
    ("substitute.kind", observations.SubstituteKind),
    ("lifecycle.status", declarations.LifecycleStatus),
    ("compliance.rohs_status", declarations.RohsStatus),
    ("supply.organization_control.control_type", declarations.ControlType),
    ("physical.msl", objects.Msl),
    ("document.kind", objects.DocumentKind),
    ("notice.kind", objects.NoticeKind),
    ("parameter.qualifier", parameters.Qualifier),
    ("supply.parameter_observations.missing_reason", MissingReason),
    ("supply.price_observations.assertion_type", AssertionType),
]


def test_the_contract_is_registered_and_binds_every_matrix_field() -> None:
    assert CONTRACT_ID in {item.contract_id for item in registered_contracts()}
    contract = supply_contract()
    assert contract.schema == "supply"
    assert binding_problems(matrix(), contract) == []
    fields = [field for group in matrix().groups for field in group.fields]
    tagged = {field.id for field in fields if field.type == "classification"}
    assert {field.id for field in fields} - tagged <= set(columns(contract))
    assert tagged == {"classification.core.organization_roles.scheme"}


def _changed(contract: Contract, target: str, **changes: Any) -> Contract:
    tables = []
    for table in contract.tables:
        fields = tuple(
            dataclasses.replace(field, **changes) if field.field_id == target else field
            for field in table.fields
        )
        tables.append(dataclasses.replace(table, fields=fields))
    return dataclasses.replace(contract, tables=tuple(tables))


def _policy(contract: Contract, field_id: str, **changes: Any) -> Contract:
    _, field = columns(contract)[field_id]
    declared = extensions(field)
    if changes:
        declared["updatePolicy"].update(changes)
    else:
        del declared["updatePolicy"]
    return _changed(contract, field_id, extensions_json=json.dumps(declared))


def test_binding_reports_every_difference() -> None:
    contract = supply_contract()
    contract = _changed(contract, "physical.pin_count", logical_type="string")
    contract = _changed(contract, "stock.kind", enum=("on_hand",))
    contract = _changed(contract, "part.mpn", field_id="supply.manufacturer_parts.mpn")
    contract = _changed(contract, "part.series", field_id="series.name")
    contract = _policy(contract, "price.unit_price", mode="priority")
    contract = _policy(contract, "offer.sku")
    assert binding_problems(matrix(), contract) == [
        "matrix field part.mpn is not a contract column",
        "matrix field part.series is not a contract column",
        "contract field series.name is neither a matrix field nor under supply.",
        "field offer.sku: no selection policy",
        "field physical.pin_count: contract type string differs from matrix type integer",
        "field price.unit_price: selection mode priority differs from the specification's "
        "latest_observed",
        "field stock.kind: contract enum differs from the matrix",
    ]


def test_selection_policies_follow_the_update_policy_modes() -> None:
    declared = policies(supply_contract())
    assert declared["part.mpn"].mode == declared["part.manufacturer"].mode == "fixed"
    assert declared["part.mpn_normalized"].minimum_evidence_class == "derived"
    assert {declared[key].mode for key in ("organization.alias", "substitute.kind")} == {
        "accumulate"
    }
    assert declared["stock.quantity"].freshness_seconds == 86400
    assert declared["price.unit_price"].freshness_seconds == 7 * 86400
    assert declared["stock.quantity"].high_impact and declared["organization.parent"].high_impact
    # Never inferred: a derived or extracted origin is not eligible for selection.
    assert declared["trade.country_of_origin"].minimum_evidence_class == "primary"
    assert declared["organization.country"].minimum_evidence_class == "secondary"


@pytest.mark.parametrize(("field_id", "vocabulary"), VOCABULARIES)
def test_typed_vocabularies_equal_the_contract_enums(field_id: str, vocabulary: Any) -> None:
    _, field = columns(supply_contract())[field_id]
    assert field.enum == get_args(vocabulary.__value__)


def test_one_fixture_row_per_table_uses_exactly_the_contract_columns() -> None:
    rows = one_of_each()
    contract = supply_contract()
    assert {row.TABLE for row in rows} == {table.name for table in contract.tables}
    for row in rows:
        names = {field.name for field in contract.table(row.TABLE).fields}
        assert set(row.row()) == names, row.TABLE


def _wire(value: object) -> object:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
    return value


def _schema(table: str) -> Draft202012Validator:
    return Draft202012Validator(json.loads((GENERATED / f"{table}.json").read_text()))


def test_fixture_rows_validate_against_the_generated_wire_schemas() -> None:
    for row in one_of_each():
        payload = {key: _wire(value) for key, value in row.row().items() if value is not None}
        errors = list(_schema(row.TABLE).iter_errors(payload))
        assert errors == [], row.TABLE


@pytest.mark.parametrize("missing", ["quantity", "currency", "observed_at"])
def test_the_wire_schema_also_rejects_an_incomplete_price_break(missing: str) -> None:
    row = next(row for row in one_of_each() if row.TABLE == "price_observations")
    payload = {key: _wire(value) for key, value in row.row().items() if value is not None}
    del payload[missing]
    assert not _schema("price_observations").is_valid(payload)


def _domain(field_id: str, entity: str | None = None) -> Contract:
    base = supply_contract()
    table = base.table("manufacturer_parts")
    field = dataclasses.replace(table.fields[1], field_id=field_id)
    declared = {"entityClass": entity} if entity else {}
    return dataclasses.replace(
        base,
        contract_id="kn.domain.example",
        tables=(dataclasses.replace(table, fields=(field,), extensions_json=json.dumps(declared)),),
    )


def test_a_domain_contract_extends_supply_and_never_redefines_it() -> None:
    assert extension_problems(_domain("example.parts.manufacturer_kn_id"), matrix()) == []
    assert extension_problems(_domain("part.mpn"), matrix()) == [
        "kn.domain.example: manufacturer_parts.manufacturer_kn_id redefines supply field part.mpn"
    ]
    assert extension_problems(_domain("param.example.gain"), matrix())
    assert extension_problems(
        _domain("example.parts.kn_id", "core.manufacturer_part"), matrix()
    ) == ["kn.domain.example: manufacturer_parts redefines supply class core.manufacturer_part"]


def test_no_registered_contract_redefines_a_supply_field() -> None:
    for contract in registered_contracts():
        assert extension_problems(contract, matrix()) == [], contract.contract_id
