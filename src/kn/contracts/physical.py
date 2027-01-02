"""Validate the bounded PostgreSQL template inputs before building metadata."""

import json
from collections.abc import Sequence
from typing import Any

from kn.contracts.diagnostics import ContractError, Location
from kn.contracts.key_owners import owned_keys
from kn.contracts.model import Contract, Field, Table
from kn.contracts.names import (
    IDENTIFIER,
    check_name,
    foreign_key_name,
    presence_name,
    primary_key_name,
    table_references,
    unique_name,
)
from kn.keys.forms import KIND_ROLES

UNIQUE_METHOD = "btree"
GEOMETRY_CHECK = "geometry"
ENUM_CHECK = "enum"
PRECISION_CHECK = "precision"
KEY_CHECK = "key"
EXACTLY_ONE = "exactly_one"
# The first field of the rule excludes each of the others.
EXCLUDES = "excludes"


def extensions(node: Field | Table) -> dict[str, Any]:
    return dict(json.loads(node.extensions_json))


def check_kinds(field: Field) -> tuple[str, ...]:
    """The generated check constraints of a field, in the order the templates emit them."""
    kinds = [GEOMETRY_CHECK] if extensions(field).get("spatialProfile") else []
    if field.enum:
        kinds.append(ENUM_CHECK)
    if field.partial_date:
        kinds.append(PRECISION_CHECK)
    # Lint admits a physical type only for the native form of a key or digest.
    if field.physical_type:
        kinds.append(KEY_CHECK)
    return tuple(kinds)


def presence_rules(table: Table) -> list[dict[str, Any]]:
    """Table-level null rules; the lint schema bounds them to three closed kinds."""
    return list(extensions(table).get("presence", []))


def presence_holds(rule: str, present: Sequence[bool]) -> bool:
    """Whether the stated fields of one row, in the order of the rule, keep that null rule."""
    if rule == EXCLUDES:
        return not (present[0] and any(present[1:]))
    return sum(present) == 1 if rule == EXACTLY_ONE else sum(present) in {0, len(present)}


def column_names(table: Table, refs: list[str], path: Location = ()) -> list[str]:
    names = {field.name: field.name for field in table.fields}
    names.update({field.field_id: field.name for field in table.fields})
    if any(ref not in names for ref in refs):
        raise ContractError(
            path, "reference", "physical design must reference existing table fields"
        )
    result = [names[ref] for ref in refs]
    if len(result) != len(set(result)):
        raise ContractError(path, "reference", "physical design must not repeat a column")
    return result


def owned_fields(owner: str, table: Table) -> tuple[Field, ...]:
    """The content and operation keys that `owner`, a `<contract>/<table>`, derives for its rows."""
    keys = {
        field.name: key["kinds"]
        for field in table.fields
        if (key := extensions(field).get("key")) and key["role"] in KIND_ROLES
    }
    owned = owned_keys(
        owner,
        keys,
        primary=table.primary_key,
        linked={name for item in table_references(table) for name in item.fields},
        unique=_singly_unique(table),
    )
    return tuple(field for field in table.fields if field.name in owned)


def _singly_unique(table: Table) -> set[str]:
    """Columns that a complete unique index covers alone; a partial index leaves rows out."""
    covered = {
        index["fields"][0]
        for index in extensions(table).get("index", [])
        if index["unique"] and "whereNull" not in index and len(index["fields"]) == 1
    }
    return {field.name for field in table.fields if {field.name, field.field_id} & covered}


def unique_keys(owner: str, table: Table) -> tuple[Field, ...]:
    """Keys that this table derives apart from its primary key, one row each.

    A writer names such a key in `ON CONFLICT`, so its constraint is never deferrable. A key that a
    complete unique index already covers, or that several rows share, needs none.
    """
    covered = _singly_unique(table)
    return tuple(
        field
        for field in owned_fields(owner, table)
        if field.name not in covered
        and "repeats" not in extensions(field)["key"]
        and table.primary_key != (field.name,)
    )


def relation_names(contract: Contract) -> list[str]:
    """Tables and indexes, with those of primary and unique keys, share one namespace per schema."""
    tables = contract.tables
    names = [name for table in tables for name in (table.name, primary_key_name(table))]
    names.extend(
        unique_name(table, field)
        for table in tables
        for field in unique_keys(f"{contract.contract_id}/{table.name}", table)
    )
    names.extend(index["name"] for table in tables for index in extensions(table).get("index", []))
    return names


def validate_physical(contract_id: str, tables: tuple[Table, ...]) -> None:
    """Fail closed for combinations PostgreSQL cannot implement without more intent."""
    # Tables and indexes, including primary key indexes, share one namespace per schema.
    relations: dict[str, Location] = {}
    for number, table in enumerate(tables):
        _unique(relations, table.name, ("schema", number, "name"))
        _unique(relations, primary_key_name(table), ("schema", number, "name"))
        for field in unique_keys(f"{contract_id}/{table.name}", table):
            _unique(relations, unique_name(table, field), ("schema", number, "name"))
    for number, table in enumerate(tables):
        path: Location = ("schema", number)
        meta = extensions(table)
        for index in meta.get("index", []):
            _index(table, index, relations, path)
        partition = meta.get("partition")
        if partition:
            keys = column_names(table, partition["fields"], path)
            if not set(keys) <= set(table.primary_key):
                raise ContractError(
                    path, "partition", "include partition columns in the primary key"
                )
        _constraints(table, path)


def _unique(seen: dict[str, Location], name: str, path: Location) -> None:
    if name in seen:
        raise ContractError(
            path, "name", "rename objects whose generated PostgreSQL names coincide"
        )
    seen[name] = path


def _constraints(table: Table, path: Location) -> None:
    """Primary, foreign, and check constraint names are unique within their table."""
    names: dict[str, Location] = {primary_key_name(table): path}
    for reference in table_references(table):
        _unique(names, foreign_key_name(table, reference), path)
    for number, field in enumerate(table.fields):
        location = (*path, "properties", number)
        for kind in check_kinds(field):
            _unique(names, check_name(table, field, kind), location)
        if extensions(field).get("spatialProfile"):
            _spatial(field, location)
    for rule in presence_rules(table):
        _unique(names, presence_name(table, rule["name"]), path)
        columns = column_names(table, rule["fields"], path)
        if any(field.required for field in table.fields if field.name in columns):
            raise ContractError(path, "presence", "presence rules require nullable fields")


def _index(table: Table, index: dict[str, Any], names: dict[str, Location], path: Location) -> None:
    if not IDENTIFIER.fullmatch(index["name"]):
        raise ContractError(path, "index", "use an SQL index name of at most 48 characters")
    _unique(names, index["name"], path)
    columns = column_names(table, index["fields"], path)
    if index["unique"] and index["method"] != UNIQUE_METHOD:
        raise ContractError(path, "index", "unique indexes require btree")
    if index["method"] in {"hash", "spgist"} and len(columns) != 1:
        raise ContractError(path, "index", "hash and spgist indexes require one column")
    if "whereNull" in index:
        name = column_names(table, [index["whereNull"]], path)[0]
        if next(field for field in table.fields if field.name == name).required:
            raise ContractError(path, "index", "partial index predicate requires a nullable field")
    if index.get("nullsNotDistinct"):
        _nulls_not_distinct(table, index["unique"], set(columns), path)
    partition = extensions(table).get("partition")
    if (
        partition
        and index["unique"]
        and not set(column_names(table, partition["fields"], path)) <= set(columns)
    ):
        raise ContractError(path, "partition", "unique indexes must include partition columns")


def _nulls_not_distinct(table: Table, unique: bool, columns: set[str], path: Location) -> None:
    nullable = {field.name for field in table.fields if not field.required}
    if not unique or not nullable & columns:
        raise ContractError(
            path, "index", "nullsNotDistinct requires a unique index with a nullable field"
        )


def _spatial(field: Field, path: Location) -> None:
    if field.logical_type != "string" or field.primary_key or field.enum or field.partial_date:
        raise ContractError(
            path, "spatialProfile", "use WKT string fields without scalar checks or primary keys"
        )
