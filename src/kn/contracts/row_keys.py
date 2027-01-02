"""Derive the key of a stored row from its registered recipe.

A recipe names stable field IDs. The contract tells which column holds each one, so a renamed or a
new column changes no key, and a row never decides what its key covers.
"""

from collections.abc import Iterator, Mapping
from datetime import date, datetime
from typing import Any

from kn_ontology.contracts.key_registry import Member
from kn_ontology.keys import text_digest

from kn.contracts.model import Contract
from kn.contracts.physical import extensions
from kn.keys.forms import DIGEST_ROLES
from kn.keys.kinds import RECIPES
from kn.keys.recipe import ARCHIVE_PREFIX
from kn.keys.registry import derive, fits_key

type _Source = tuple[Member, str, bool]
_RECIPES = {item.label: item for item in RECIPES}
# By contract digest and kind: hashing a whole contract for each row would cost more than its key.
_SOURCES: dict[tuple[str, str], tuple[_Source, ...]] = {}


def row_key(contract: Contract, label: str, row: Mapping[str, Any]) -> str:
    """The key of kind `label` for a row given by column name."""
    fields = {
        item.name: _value(item, row[column], hashed)
        for item, column, hashed in _sources(contract, label)
    }
    return derive(label, fields).text


def fits_row_key(contract: Contract, label: str, row: Mapping[str, Any]) -> bool:
    """Whether the texts of a row fit in its key. One that is hashed first always does."""
    texts = (
        row[column]
        for item, column, hashed in _sources(contract, label)
        if item.value.type != "digest" and not hashed and isinstance(row[column], str)
    )
    return fits_key(*texts)


def _sources(contract: Contract, label: str) -> tuple[_Source, ...]:
    found = _SOURCES.get((contract.digest, label))
    if found is None:
        found = _SOURCES[contract.digest, label] = tuple(_bound(contract, label))
    return found


def _bound(contract: Contract, label: str) -> Iterator[_Source]:
    """Each recipe member with its column, and whether the column enters by its text digest."""
    recipe = _RECIPES[label]
    table = contract.table(str(recipe.table).partition("/")[2])
    fields = {field.field_id: field for field in table.fields}
    for item in recipe.members:
        field = fields[item.field_id]
        role = extensions(field).get("key", {}).get("role")
        hashed = item.value.type == "digest" and role not in DIGEST_ROLES
        yield item, field.name, hashed


def _value(item: Member, value: Any, hashed: bool) -> object:
    if value is None:
        return None
    if hashed:
        return text_digest(value)
    if item.value.type == "union":
        return fetch_reference(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if item.value.type == "large_integer":
        return str(value)
    return value


def fetch_reference(text: str) -> dict[str, str]:
    """The two forms of a fetch reference as key input; the recipe refuses any other spelling."""
    return {"type": "archive" if text.startswith(ARCHIVE_PREFIX) else "staged", "value": text}
