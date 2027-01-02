"""The registered supply storage contract and its binding to the fixed coverage matrix.

Every matrix field is one contract column with the same stable field ID, type, enum and stored
unit, and it declares the selection policy that canonical fact selection reads. Other columns are
structural keys and provenance under the `supply.` namespace. Domains extend these definitions:
`extension_problems` refuses a domain contract that redeclares a supply field or class.
"""

from collections.abc import Iterator, Mapping
from functools import cache
from typing import Any

import sqlalchemy as sa

from kn.contracts.loader import load_contract
from kn.contracts.model import Contract, Field
from kn.contracts.physical import extensions
from kn.contracts.schemas import RESOURCES
from kn.contracts.sqlalchemy import metadata
from kn.evidence.policy import UpdatePolicy
from kn.semantic.classification import classified_scheme
from kn.supply.coverage_model import Coverage, SupplyField

CONTRACT_ID = "kn.core.supply"
CONTRACT = RESOURCES / "supply" / "1.0.0.json"
REFERENCES = RESOURCES / "supply" / "references.json"
STRUCTURAL_PREFIX = "supply."
SUPPLY_CLASS_PREFIX = "core."
# Matrix type to ODCS logical type; every other matrix type is a string.
LOGICAL_TYPES = {
    "integer": "integer",
    "decimal": "number",
    "quantity": "number",
    "datetime": "timestamp",
    "boolean": "boolean",
}
# The specification's mode table: time series and declared status use the latest observation,
# identity attributes hold their first authoritative value.
LATEST_OBSERVED_PREFIXES = ("price.", "stock.", "leadtime.")
LATEST_OBSERVED = frozenset({"lifecycle.status"})
FIXED = frozenset({"part.manufacturer", "part.mpn", "offer.supplier", "offer.sku"})


@cache
def supply_contract() -> Contract:
    return load_contract(CONTRACT, references=REFERENCES)


@cache
def supply_tables(schema: str | None = None) -> dict[str, sa.Table]:
    """Contract tables by name, compiled once per schema; tests may use a scratch schema."""
    return {table.name: table for table in metadata(supply_contract(), schema).tables.values()}


def columns(contract: Contract) -> dict[str, tuple[str, Field]]:
    """Table name and field by stable field ID."""
    return {
        field.field_id: (table.name, field) for table in contract.tables for field in table.fields
    }


def policies(contract: Contract) -> dict[str, UpdatePolicy]:
    """Declared selection policies by stable field ID."""
    return {
        field_id: UpdatePolicy.model_validate(value)
        for field_id, (_, field) in columns(contract).items()
        if (value := extensions(field).get("updatePolicy")) is not None
    }


def supply_namespaces(coverage: Coverage) -> frozenset[str]:
    """Field ID prefixes that belong to the supply model, with the dictionary's `param.`."""
    found = {field.id.split(".", 1)[0] for group in coverage.groups for field in group.fields}
    return frozenset({*found, "param", STRUCTURAL_PREFIX.rstrip(".")})


def binding_problems(coverage: Coverage, contract: Contract) -> list[str]:
    """Every difference between the fixed matrix and the storage contract."""
    found = columns(contract)
    fields = [field for group in coverage.groups for field in group.fields]
    # A classification is an entity tag. The semantic contract keeps it for every domain.
    tagged = {field.id for field in fields if field.type == "classification"}
    matrix = {field.id: field for field in fields if field.id not in tagged}
    return [
        *(
            f"matrix field {field_id} names no classification scheme"
            for field_id in sorted(tagged)
            if classified_scheme(field_id) is None
        ),
        *(
            f"matrix field {field_id} is not a contract column"
            for field_id in sorted(set(matrix) - set(found))
        ),
        *(
            f"contract field {field_id} is neither a matrix field nor under {STRUCTURAL_PREFIX}"
            for field_id in sorted(set(found) - set(matrix))
            if not field_id.startswith(STRUCTURAL_PREFIX)
        ),
        *(
            problem
            for field_id in sorted(set(matrix) & set(found))
            for problem in _field_problems(matrix[field_id], found[field_id][1])
        ),
    ]


def _field_problems(expected: SupplyField, field: Field) -> Iterator[str]:
    label = f"field {expected.id}"
    declared = extensions(field)
    if field.logical_type != LOGICAL_TYPES.get(expected.type, "string"):
        yield f"{label}: contract type {field.logical_type} differs from matrix type {expected.type}"
    if tuple(field.enum) != (expected.enum or ()):
        yield f"{label}: contract enum differs from the matrix"
    if field.partial_date != (expected.type == "date"):
        yield f"{label}: matrix dates are partial ISO dates"
    units: Mapping[str, Any] = declared.get("units", {})
    if units.get("normalizedUnit") != expected.unit:
        yield f"{label}: stored unit differs from the matrix unit {expected.unit}"
    policy = declared.get("updatePolicy")
    if policy is None:
        yield f"{label}: no selection policy"
        return
    mode = UpdatePolicy.model_validate(policy).mode
    expected_mode = _expected_mode(expected.id)
    if expected_mode is not None and mode != expected_mode:
        yield f"{label}: selection mode {mode} differs from the specification's {expected_mode}"


def _expected_mode(field_id: str) -> str | None:
    if field_id in LATEST_OBSERVED or field_id.startswith(LATEST_OBSERVED_PREFIXES):
        return "latest_observed"
    if field_id in FIXED:
        return "fixed"
    return None


def extension_problems(domain: Contract, coverage: Coverage) -> list[str]:
    """A domain contract extends supply by KN ID and its own field IDs; it never redefines."""
    if domain.contract_id == CONTRACT_ID:
        return []
    namespaces = supply_namespaces(coverage)
    problems = [
        f"{domain.contract_id}: {table.name}.{field.name} redefines supply field {field.field_id}"
        for table in domain.tables
        for field in table.fields
        if field.field_id.split(".", 1)[0] in namespaces
    ]
    problems.extend(
        f"{domain.contract_id}: {table.name} redefines supply class {entity}"
        for table in domain.tables
        if isinstance(entity := extensions(table).get("entityClass"), str)
        and entity in _supply_classes()
    )
    return problems


@cache
def _supply_classes() -> frozenset[str]:
    return frozenset(
        entity
        for table in supply_contract().tables
        if isinstance(entity := extensions(table).get("entityClass"), str)
        and entity.startswith(SUPPLY_CLASS_PREFIX)
    )
