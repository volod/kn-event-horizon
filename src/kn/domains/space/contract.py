"""The registered canonical space storage contract."""

from functools import cache

import sqlalchemy as sa

from kn.contracts.loader import load_contract
from kn.contracts.model import Contract
from kn.contracts.model import Field as StoredField
from kn.contracts.model import Table as StoredTable
from kn.contracts.physical import extensions
from kn.contracts.registry import registered_contracts
from kn.contracts.schemas import RESOURCES
from kn.contracts.sqlalchemy import metadata
from kn.domains.space.model import Field as SpecField
from kn.domains.space.model import Table as SpecTable
from kn.domains.space.schema import CONTRACT_ID, TABLES, field_id, table_names
from kn.evidence.policy import UpdatePolicy

CONTRACT = RESOURCES / "space" / "1.0.0.json"
REFERENCES = RESOURCES / "space" / "references.json"


@cache
def space_contract() -> Contract:
    return load_contract(CONTRACT, references=REFERENCES)


@cache
def space_tables(schema: str | None = None) -> dict[str, sa.Table]:
    """Contract tables by name, compiled once per schema; tests may use a scratch schema."""
    return {table.name: table for table in metadata(space_contract(), schema).tables.values()}


def binding_problems(contract: Contract | None = None) -> list[str]:
    """Every difference between the reviewed table specs and the registered contract."""
    contract = contract or space_contract()
    problems: list[str] = []
    if contract.contract_id != CONTRACT_ID:
        problems.append(f"contract id {contract.contract_id} differs from {CONTRACT_ID}")
    found = {table.name: table for table in contract.tables}
    expected = set(table_names())
    problems.extend(f"missing table {name}" for name in sorted(expected - set(found)))
    problems.extend(f"unexpected table {name}" for name in sorted(set(found) - expected))
    for spec in TABLES:
        table = found.get(spec.name)
        if table is not None:
            problems.extend(_table_problems(spec, table))
    return problems


def _table_problems(spec: SpecTable, table: StoredTable) -> list[str]:
    columns = {field.name: field for field in table.fields}
    problems: list[str] = []
    for field in spec.fields:
        stored = columns.get(field.name)
        if stored is None:
            problems.append(f"{spec.name}.{field.name} is missing")
            continue
        problems.extend(_field_problems(spec.name, field, stored))
    extra = set(columns) - {field.name for field in spec.fields}
    problems.extend(f"{spec.name}.{name} is not in the reviewed spec" for name in sorted(extra))
    return problems


def _field_problems(table: str, field: SpecField, stored: StoredField) -> list[str]:
    problems: list[str] = []
    if stored.field_id != field_id(table, field.name):
        problems.append(f"{table}.{field.name} field ID differs")
    if stored.logical_type != field.logical:
        problems.append(f"{table}.{field.name} type differs")
    policy = extensions(stored).get("updatePolicy")
    if field.policy and (
        policy is None or UpdatePolicy.model_validate(policy).mode != field.policy
    ):
        problems.append(f"{table}.{field.name} selection policy differs")
    return problems


def satcom_boundary_problems() -> list[str]:
    """SATCOM and canonical space contracts share a schema and never a table or field ID."""
    contracts = {item.contract_id: item for item in registered_contracts()}
    satcom = contracts.get("kn.space.satcom")
    space = contracts.get(CONTRACT_ID)
    if satcom is None or space is None:
        return ["register both kn.space.satcom and kn.space.model"]
    problems: list[str] = []
    satcom_tables = {table.name for table in satcom.tables}
    space_tables_ = {table.name for table in space.tables}
    overlap = satcom_tables & space_tables_
    problems.extend(f"table {name} is registered twice" for name in sorted(overlap))
    satcom_fields = {field.field_id for table in satcom.tables for field in table.fields}
    space_fields = {field.field_id for table in space.tables for field in table.fields}
    problems.extend(
        f"field ID {item} is registered twice" for item in sorted(satcom_fields & space_fields)
    )
    if any(not field.startswith("space.satcom.") for field in satcom_fields):
        problems.append("SATCOM field IDs must stay under space.satcom.")
    return problems
