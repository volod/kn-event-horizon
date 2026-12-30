"""Require every key, digest and identifier column of a storage contract to declare its identity.

The rules read the linted document, so `kn contract lint` names a column before anything compiles.
A column needs `kn.key` when it is part of a primary or foreign key, or when its name or its
description says that it holds a key, a digest or an identifier. A JSON column states the keys inside
it with `kn.nestedKeys`, and an empty list states that there are none.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cache
from typing import Any

from kn.contracts.diagnostics import ContractError, Location
from kn.contracts.key_owners import owned_keys
from kn.contracts.names import IDENTIFIER
from kn.keys.forms import DIGEST_ROLES, KIND_ROLES, REFERENCE_ROLES, ROLES, UUID_ROLES
from kn.keys.kinds import RECIPES
from kn.keys.registry import registry

STORAGE = "kn.storageSchema"
KEY = "kn.key"
NESTED = "kn.nestedKeys"
UUID = "uuid"
BYTES = "bytea"
_NAMED = re.compile(
    r"(^|_)(id|ids|key|keys|digest|sha256|hash|ref|checksum|fingerprint"
    # What a source, a person or a counterpart is called, and what a record cites.
    r"|mpn|sku|gtin|lei|evidence|reference|resource|actor|reviewer|curator|approver|namespace)$"
)
_DESCRIBED = re.compile(r"SHA-256|\bdigest\b|\bidentifier\b|\bID\b", re.IGNORECASE)
# A key is a UUID. Its description reaches the documents and the models of every engine.
_HASHED = re.compile(r"SHA-?256|64.hex", re.IGNORECASE)
_JSON = re.compile(r"_json$")
_JSON_DESCRIBED = re.compile(r"\bcanonical json\b", re.IGNORECASE)
# These extensions make a string column a value list, a date or a shape, never an identifier.
_VALUES = ("kn.enum", "kn.enumRef", "kn.partialDate", "kn.spatialProfile")
# Reasons that place the target outside this contract, or in no table at all.
_ELSEWHERE = frozenset({"other_contract", "unstored"})


@dataclass(frozen=True)
class Column:
    name: str
    logical: str
    primary: bool
    description: str
    physical: str | None
    meta: dict[str, Any]
    path: Location

    @property
    def label(self) -> str:
        """The column's own name, which is safe to show once it is a plain identifier."""
        return self.name if IDENTIFIER.fullmatch(self.name) else "this column"


@dataclass(frozen=True)
class Shape:
    """What the rules need to know about the table of a column."""

    contract: str
    primary: tuple[str, ...]
    linked: frozenset[str]
    unique: frozenset[str]
    owned: frozenset[str]


@cache
def _tables() -> dict[str, str | None]:
    """The table that each accepted kind keys; producer kinds have none in KN."""
    own = {item.label: item.table for item in RECIPES}
    return {kind.label: own.get(kind.label) for kind in registry().kinds}


def check_key_roles(data: dict[str, Any]) -> None:
    """Refuse the first column whose identity is missing or contradicts its use."""
    if STORAGE not in _meta(data):
        return
    for number, table in enumerate(data.get("schema", [])):
        columns = tuple(_columns(table, ("schema", number)))
        shape = _shape(data["id"], table, columns)
        for column in columns:
            _column(column, shape)


def _meta(node: dict[str, Any]) -> dict[str, Any]:
    return {item["property"]: item["value"] for item in node.get("customProperties", [])}


def _columns(table: dict[str, Any], path: Location) -> Iterator[Column]:
    for index, field in enumerate(table.get("properties", [])):
        yield Column(
            field.get("name", ""),
            field.get("logicalType", ""),
            field.get("primaryKey", False),
            field.get("description", ""),
            field.get("physicalType"),
            _meta(field),
            (*path, "properties", index),
        )


def _shape(contract: str, table: dict[str, Any], columns: tuple[Column, ...]) -> Shape:
    references = [item.meta["kn.foreignKey"] for item in columns if "kn.foreignKey" in item.meta]
    primary = tuple(item.name for item in columns if item.primary)
    linked = frozenset(name for item in references for name in item["fields"])
    unique = _singly_unique(table, columns)
    roles = {item.name: item.meta[KEY] for item in columns if KEY in item.meta}
    owned = owned_keys(
        f"{contract}/{table.get('name')}",
        {name: key.get("kinds", ()) for name, key in roles.items() if key["role"] in KIND_ROLES},
        primary=primary,
        linked=linked,
        unique=unique,
    )
    return Shape(contract, primary, linked, unique, owned | _named_rows(primary, linked, roles))


def _singly_unique(table: dict[str, Any], columns: tuple[Column, ...]) -> frozenset[str]:
    """Columns that a complete unique index covers alone; a partial index leaves rows out."""
    ids = {item.meta.get("kn.fieldId"): item.name for item in columns}
    return frozenset(
        ids.get(item["fields"][0], item["fields"][0])
        for item in _meta(table).get("kn.index", [])
        if item["unique"] and "whereNull" not in item and len(item["fields"]) == 1
    )


def _named_rows(
    primary: tuple[str, ...], linked: frozenset[str], roles: dict[str, dict[str, Any]]
) -> frozenset[str]:
    """An object ID or a journal event names its row when it is the whole primary key."""
    if len(primary) != 1 or primary[0] in linked:
        return frozenset()
    role = roles.get(primary[0], {}).get("role")
    return frozenset(primary) if role in {"opaque_id", "event_identity"} else frozenset()


def _column(column: Column, shape: Shape) -> None:
    _nested(column)
    value = column.meta.get(KEY)
    if value is None:
        if column.physical is not None:
            raise _error(column, "role", "declare kn.key with its physicalType")
        if _identifies(column, shape):
            raise _error(column, "role", f"declare kn.key with one role: {', '.join(ROLES)}")
        return
    if column.logical != "string" or any(name in column.meta for name in _VALUES):
        raise _error(column, "role", "declare kn.key on plain string fields")
    _kinds(column, value)
    if NESTED in column.meta:
        raise _error(column, "nestedKeys", "a column is one key or a document that holds keys")
    _physical(column, value["role"])
    _reference(column, value, shape)


def _nested(column: Column) -> None:
    """The keys inside a document obey the same rules for kinds as a key column."""
    if NESTED not in column.meta:
        if column.logical == "string" and _is_json(column):
            hint = "declare kn.nestedKeys, an empty list when it has none"
            raise _error(column, "nestedKeys", hint)
        return
    if column.logical != "string":
        raise _error(column, "nestedKeys", "declare kn.nestedKeys on canonical JSON text")
    for item in column.meta[NESTED]:
        _kinds(column, item)


def _is_json(column: Column) -> bool:
    return bool(_JSON.search(column.name) or _JSON_DESCRIBED.search(column.description))


def _identifies(column: Column, shape: Shape) -> bool:
    if column.logical != "string" or _is_json(column):
        return False
    if any(name in column.meta for name in _VALUES):
        return False
    return (
        column.primary
        or column.name in shape.linked | shape.unique
        or bool(_NAMED.search(column.name) or _DESCRIBED.search(column.description))
    )


def _kinds(column: Column, value: dict[str, Any]) -> None:
    kinds = value.get("kinds", [])
    if value["role"] in KIND_ROLES and not kinds:
        raise _error(column, "kind", "name the registered kinds that the key column accepts")
    if kinds and value["role"] not in KIND_ROLES | {"archive_identity"}:
        raise _error(column, "kind", "only keys and archive references accept kinds")
    if not set(kinds) <= _tables().keys():
        raise _error(column, "kind", "accept only kinds of the KN key registry")


def stored_type(role: str) -> str | None:
    """The `physicalType` that a role requires, or None for text of another owner."""
    return UUID if role in UUID_ROLES else BYTES if role in DIGEST_ROLES else None


def _physical(column: Column, role: str) -> None:
    """The native form follows from the role. A column without one still stores text."""
    expected = stored_type(role)
    if column.physical is not None and column.physical != expected:
        hint = f"use physicalType {expected}" if expected else "leave out physicalType for text"
        raise ContractError((*column.path, "physicalType"), "physicalType", hint)
    if column.physical == UUID and _HASHED.search(column.description):
        raise _error(column, "role", "describe the key, which is a UUID and not a digest")


def _reference(column: Column, value: dict[str, Any], shape: Shape) -> None:
    linked, reason = column.name in shape.linked, value.get("unlinked")
    owned = column.name in shape.owned
    if "repeats" in value and (
        not owned or column.name in shape.unique or shape.primary == (column.name,)
    ):
        raise _error(column, "unique", "state repeats only on a derived key that rows share")
    needed = value["role"] in REFERENCE_ROLES and not owned and not linked
    if needed and reason is None:
        raise _error(column, "reference", "add kn.foreignKey, or state why in kn.key unlinked")
    if reason is not None and not needed:
        raise _error(
            column, "reference", "state unlinked only for a reference without a foreign key"
        )
    if reason in _ELSEWHERE and any(
        (_tables()[kind] or "").startswith(f"{shape.contract}/") for kind in value.get("kinds", [])
    ):
        raise _error(column, "reference", "a table of this contract holds the target")


def _error(column: Column, rule: str, hint: str) -> ContractError:
    return ContractError(column.path, rule, f"{column.label}: {hint}")
