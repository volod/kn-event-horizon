"""Read counterpart objects as interchange values, for one export plan and for its apply.

Both read a value through `native_values` and `native_links`, so apply can compare what it finds
with what the plan shows.
"""

from collections.abc import Collection, Iterator, Mapping
from dataclasses import replace
from decimal import Decimal
from typing import Any

from kn.contracts.model import decimal_text
from kn.interchange.inventree.export.choose import Candidate
from kn.interchange.inventree.export.grouping import groups_of
from kn.interchange.inventree.export.model import METADATA, ORDER
from kn.interchange.inventree.export.shapes import Link, Remote
from kn.interchange.inventree.imports.pages import document, parse
from kn.interchange.inventree.imports.wire import json_value
from kn.interchange.inventree.mapping import FieldMapping, ResourceMapping
from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.inventree.session import Connection
from kn.interchange.ledger.model import Binding
from kn.interchange.sync.sent import SentValues, keeps

METADATA_PATH = "/api/metadata/{model}/{key}/"
_FIELDS = "fields"
_PAGE = 100


def counterpart_objects(
    connection: Connection, adapter: InventreeProfile, page_size: int = _PAGE
) -> tuple[Remote, ...]:
    """Every writable object, with native fields translated. A reference is a link, not a value."""
    found: list[Remote] = []
    for name in ORDER:
        mapping = adapter.resource(name)
        if mapping is None:
            continue
        for item in _pages(connection, mapping.endpoint, page_size):
            values, links = native_values(mapping, item), native_links(mapping, item)
            subject, once = native_subject(mapping, item), _once(mapping, item)
            found.append(Remote(name, str(item["pk"]), values, links, subject, once))
    return tuple(found)


def changed_metadata(
    chosen: tuple[Candidate, ...],
    bindings: Collection[Binding],
    last_writes: SentValues,
) -> frozenset[tuple[str, str]]:
    """The bound objects with a metadata field whose KN value is not the last one that KN wrote.

    A list does not return metadata, so each such object costs one request.
    """
    keys = {
        (item.resource, item.subject, item.series): item.counterpart_key
        for item in bindings
        if item.ended_at is None
    }
    found = set()
    for group in groups_of(chosen):
        key = keys.get((group.resource, group.kn_id, group.series))
        if key is not None and any(
            item.carrier == METADATA
            and not keeps(last_writes.get((group.resource, key, item.field_id), ()), item.value)
            for item in group.fields
        ):
            found.add((group.resource, key))
    return frozenset(found)


def with_metadata(
    connection: Connection,
    adapter: InventreeProfile,
    remotes: tuple[Remote, ...],
    wanted: Collection[tuple[str, str]],
) -> tuple[Remote, ...]:
    """The same objects. The wanted ones also hold the fields that KN keeps in their metadata."""
    return tuple(
        _with_metadata(connection, adapter, item) if (item.resource, item.key) in wanted else item
        for item in remotes
    )


def native_values(mapping: ResourceMapping, item: Mapping[str, Any]) -> dict[str, object]:
    """The interchange value of each KN-owned field that is not empty."""
    values: dict[str, object] = {}
    flags: dict[str, list[object]] = {}
    for field in mapping.fields:
        if field.reference is not None or field.owner != "kn" or field.native not in item:
            continue
        translated = _one(field, item[field.native])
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


def native_links(mapping: ResourceMapping, item: Mapping[str, Any]) -> dict[str, Link]:
    """The counterpart object that each KN-owned reference names."""
    return {
        field.field_id: Link(field.reference, str(item[field.native]))
        for field in mapping.fields
        if field.reference is not None
        and field.owner == "kn"
        and item.get(field.native) is not None
    }


def metadata_fields(payload: object) -> dict[str, object]:
    """The fields that KN keeps in the metadata of an object."""
    held = payload.get(_FIELDS) if isinstance(payload, dict) else None
    if not isinstance(held, dict):
        return {}
    return {str(name): plain(value) for name, value in held.items()}


def plain(value: object) -> object:
    """A decimal travels as text, which is how the interchange contract stores one. Inside a JSON
    value, such as a condition set, it stays a number."""
    return decimal_text(value) if isinstance(value, Decimal) else json_value(value)


def _with_metadata(connection: Connection, adapter: InventreeProfile, item: Remote) -> Remote:
    mapping = adapter.resource(item.resource)
    if mapping is None or mapping.model is None:
        return item
    reply = document(connection.get(METADATA_PATH.format(model=mapping.model, key=item.key)).body)
    held = metadata_fields(reply.get("metadata") if isinstance(reply, dict) else None)
    carried = {name: held[name] for name in mapping.metadata if held.get(name) is not None}
    return replace(item, values={**item.values, **carried})


def native_subject(mapping: ResourceMapping, item: Mapping[str, Any]) -> Link | None:
    """The object that an item belongs to, if its resource has one. A type that KN does not map gives
    a link without a resource, which is no object of KN."""
    subject = mapping.subject
    if subject is None:
        return None
    resource = subject.resource
    if subject.type_native is not None:
        named = item.get(subject.type_native)
        resource = next((name for name, model in subject.types.items() if model == named), None)
    return Link(resource or "", str(item.get(subject.native)))


def _once(mapping: ResourceMapping, item: Mapping[str, Any]) -> dict[str, object]:
    names = (name for entry in mapping.unmapped if entry.on_create for name in entry.native)
    return {name: item.get(name) for name in names}


def _pages(connection: Connection, endpoint: str, page_size: int) -> Iterator[Mapping[str, Any]]:
    offset = 0
    while True:
        page = parse(connection.get(endpoint, {"limit": page_size, "offset": offset}).body)
        yield from page.items
        offset += len(page.items)
        if page.last or not page.items or offset >= page.count:
            return


def _one(field: FieldMapping, value: object) -> object | None:
    if field.values:
        return field.values[0] if value is True else None
    return None if value is None or value == "" else plain(value)
