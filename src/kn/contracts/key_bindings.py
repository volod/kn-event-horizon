"""Hold the registered recipes to the contracts that store their fields.

A recipe names stable field IDs. Each one must name exactly one stored field or one declared logical
field, of a type that can hold the member. A column of the row that a key does not cover needs no
entry: it is an attribute, and it never changes the key.
"""

from collections.abc import Iterable, Iterator, Sequence, Set

from kn_ontology.contracts.key_registry import Member, Value

from kn.contracts.diagnostics import ContractError
from kn.contracts.model import Contract, Field, Reference, Table
from kn.contracts.physical import extensions, owned_fields
from kn.keys.forms import DIGEST_ROLES, KIND_ROLES
from kn.keys.kinds import LOGICAL_FIELDS, RECIPES
from kn.keys.recipe import FETCH, Recipe

_SCALARS = {
    "large_integer": "integer",
    "integer": "integer",
    "decimal": "number",
    "boolean": "boolean",
    "microsecond": "timestamp",
}


def same_identity(table: Table, target: Table, reference: Reference) -> bool:
    """Whether each referencing key accepts only what its target column can hold."""
    sources = {field.name: field for field in table.fields}
    targets = {field.name: field for field in target.fields}
    return all(
        name not in sources or _accepts(targets[other], sources[name])
        for name, other in zip(reference.fields, reference.target_fields, strict=True)
    )


def _accepts(target: Field, source: Field) -> bool:
    held, given = extensions(target).get("key"), extensions(source).get("key")
    if held is None or given is None:
        return held is given
    return (
        _family(held["role"]) == _family(given["role"])
        and set(given.get("kinds", ())) <= set(held.get("kinds", ()))
        and target.physical_type == source.physical_type
    )


def _family(role: str) -> str:
    """An operation key is a content key, and a hash link names a journal event."""
    if role in KIND_ROLES:
        return "content_key"
    return "event_identity" if role == "hash_link" else role


def check_bindings(contracts: Sequence[Contract], recipes: Iterable[Recipe] = RECIPES) -> None:
    """Refuse a registry whose recipes and contracts disagree."""
    problems = list(binding_problems(contracts, recipes))
    if problems:
        raise ContractError((), "binding", problems[0])


def binding_problems(
    contracts: Sequence[Contract], recipes: Iterable[Recipe] = RECIPES
) -> Iterator[str]:
    """Every difference, in recipe order."""
    tables = {
        f"{contract.contract_id}/{table.name}": table
        for contract in contracts
        for table in contract.tables
    }
    stored = {
        field.field_id: (owner, field) for owner, table in tables.items() for field in table.fields
    }
    used: set[str] = set()
    for recipe in recipes:
        used.update(item.field_id for item in recipe.members)
        for item in recipe.members:
            yield from _member_problems(recipe, item, stored)
        if recipe.table is not None and not _keyed(recipe, tables.get(recipe.table)):
            yield f"{recipe.label}: no column of {recipe.table} holds this key"
    yield from _logical_problems(stored.keys(), used)


def _keyed(recipe: Recipe, table: Table | None) -> bool:
    return table is not None and any(
        recipe.label in extensions(field)["key"]["kinds"]
        for field in owned_fields(str(recipe.table), table)
    )


def _logical_problems(stored: Set[str], used: Set[str]) -> Iterator[str]:
    yield from (
        f"{name}: a stored field cannot also be a logical field"
        for name in sorted(LOGICAL_FIELDS.keys() & stored)
    )
    yield from (f"{name}: no recipe uses it" for name in sorted(LOGICAL_FIELDS.keys() - used))


def _member_problems(
    recipe: Recipe, item: Member, stored: dict[str, tuple[str, Field]]
) -> Iterator[str]:
    where = f"{recipe.label}.{item.name}"
    found = stored.get(item.field_id)
    if found is None:
        if item.field_id not in LOGICAL_FIELDS:
            yield f"{where}: {item.field_id} is neither a stored nor a logical field"
        return
    table, field = found
    # A request key and its reviewer share a row, but the request ID is not stored.
    if recipe.table is not None and table != recipe.table:
        yield f"{where}: {item.field_id} is not a field of {recipe.table}"
    if recipe.table is not None and item.required != field.required:
        yield f"{where}: state the presence of {item.field_id}"
    if not _holds(field, item.value):
        yield f"{where}: {item.field_id} holds another type, role or kind"


def _holds(field: Field, value: Value) -> bool:
    if value.type in _SCALARS:
        return field.logical_type == _SCALARS[value.type]
    if field.logical_type != "string":
        return False
    declared = extensions(field)
    if "nestedKeys" in declared:
        return _holds_document(declared["nestedKeys"], value)
    key = declared.get("key")
    if key is None:
        # Source text of any length enters a key by its digest, because key input is bounded.
        return value.type in {"string", "digest"}
    role, kinds = key["role"], tuple(key.get("kinds", ()))
    if value == FETCH:
        staged = next(item.value.accepts for item in FETCH.members if item.name == "staged")
        return role == "archive_identity" and kinds == staged
    if value.type == "reference":
        return role in KIND_ROLES and set(kinds) == set(value.accepts)
    expected = {
        "digest": DIGEST_ROLES,
        "opaque": {"opaque_id"},
        "archive": {"archive_identity"},
        "string": {"logical_id", "native_id"},
    }
    return role in expected.get(value.type, set()) and not kinds


def _holds_document(nested: list[dict[str, object]], value: Value) -> bool:
    """A document enters a key as its text, its digest, or the collection of keys it lists."""
    if value.type in {"digest", "string"}:
        return True
    if value.item is None:
        return False
    accepted = {kind for item in nested for kind in _strings(item.get("kinds", ()))}
    return accepted == set(value.item.accepts)


def _strings(value: object) -> tuple[str, ...]:
    return tuple(str(item) for item in value) if isinstance(value, (list, tuple)) else ()
