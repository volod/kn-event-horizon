"""Read counterpart objects as interchange values for one export plan."""

from collections.abc import Iterator, Mapping
from decimal import Decimal
from typing import Any

from kn.contracts.model import decimal_text
from kn.interchange.inventree.export.model import ORDER
from kn.interchange.inventree.export.shapes import Remote
from kn.interchange.inventree.imports.pages import parse
from kn.interchange.inventree.mapping import FieldMapping, ResourceMapping
from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.inventree.session import Connection
from kn.interchange.model import InterchangeContract

_PAGE = 100


def counterpart_objects(
    connection: Connection,
    adapter: InventreeProfile,
    contract: InterchangeContract,
    page_size: int = _PAGE,
) -> tuple[Remote, ...]:
    """Every writable object, with native fields translated. A reference stays a key, not a value."""
    found: list[Remote] = []
    for name in ORDER:
        mapping = adapter.resource(name)
        if mapping is None:
            continue
        for item in _pages(connection, mapping.endpoint, page_size):
            found.append(Remote(name, str(item["pk"]), _values(mapping, item, contract)))
    return tuple(found)


def _pages(connection: Connection, endpoint: str, page_size: int) -> Iterator[Mapping[str, Any]]:
    offset = 0
    while True:
        page = parse(connection.get(endpoint, {"limit": page_size, "offset": offset}).body)
        yield from page.items
        offset += len(page.items)
        if page.last or not page.items or offset >= page.count:
            return


def _values(
    mapping: ResourceMapping, item: Mapping[str, Any], contract: InterchangeContract
) -> dict[str, object]:
    values: dict[str, object] = {}
    flags: dict[str, list[object]] = {}
    for field in mapping.fields:
        if field.reference is not None or field.owner != "kn" or field.native not in item:
            continue
        translated = _one(field, item[field.native], contract)
        if translated is None:
            continue
        if field.values:
            # Each true flag states one member of the field's set.
            flags.setdefault(field.field_id, []).append(translated)
        elif field.field_id not in values:
            values[field.field_id] = translated
    for field_id, members in flags.items():
        values[field_id] = members[0] if len(members) == 1 else members
    return values


def _one(field: FieldMapping, value: object, contract: InterchangeContract) -> object | None:
    if field.values:
        return field.values[0] if value is True else None
    if value is None or value == "":
        return None
    spec = contract.fields_by_id.get(field.field_id)
    if spec is not None and spec.value_kind == "decimal" and isinstance(value, Decimal):
        return decimal_text(value)
    if isinstance(value, Decimal):
        return decimal_text(value)
    return value
