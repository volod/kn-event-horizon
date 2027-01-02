"""InvenTree writes for an approved plan. Reads and writes use the instance connection."""

import json
from decimal import Decimal

from kn.contracts.model import decimal_text
from kn.interchange.inventree.export.errors import ExportError, GoneError, RefusedError
from kn.interchange.inventree.export.moved import MOVABLE, is_moved
from kn.interchange.inventree.export.refused import named_fields
from kn.interchange.inventree.export.remote import (
    METADATA_PATH,
    metadata_fields,
    native_links,
    native_subject,
    native_values,
    plain,
)
from kn.interchange.inventree.export.shapes import members
from kn.interchange.inventree.imports.pages import document, parse
from kn.interchange.inventree.imports.wire import json_value
from kn.interchange.inventree.mapping import FieldMapping, ResourceMapping
from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.inventree.session import BAD_REQUEST, Connection, InstanceError
from kn.interchange.ledger.keys import value_text
from kn.interchange.ledger.model import Binding

_PAGE = 100
_ABSENT = 404
KeyMap = dict[tuple[str, str, str], str]


class HttpWriter:
    """Create and update one instance. `keys` is filled as apply binds objects."""

    def __init__(self, connection: Connection, adapter: InventreeProfile) -> None:
        self._connection = connection
        self._adapter = adapter
        self.keys: KeyMap = {}

    def create(self, resource: str, body: dict[str, object]) -> str:
        mapping = self._mapping(resource)
        pk = self._submit("POST", mapping.endpoint, body).get("pk")
        if not isinstance(pk, int):
            raise ExportError("payload_invalid", "the instance did not return the new object's key")
        return str(pk)

    def write(self, resource: str, key: str, field_id: str, value: str) -> None:
        mapping = self._mapping(resource)
        parsed = json.loads(value)
        field = _field(mapping, field_id)
        if field is not None and field.reference is not None:
            sent = self._pk(field.reference, parsed)
            self._submit("PATCH", f"{mapping.endpoint}{key}/", {field.native: sent})
            return
        if field is None or field_id in mapping.metadata:
            self._merge_metadata(mapping, key, {field_id: parsed})
            return
        body: dict[str, object] = {field.native: parsed}
        if field.values:
            body = {flag.native: True for flag in _flags(mapping, field_id, parsed)}
        self._submit("PATCH", f"{mapping.endpoint}{key}/", body)

    def read(self, resource: str, key: str, field_id: str, intended: str) -> str:
        mapping = self._mapping(resource)
        field = _field(mapping, field_id)
        if field_id in mapping.metadata or field is None:
            payload = self._metadata(mapping, key)
            return value_text(metadata_fields(payload).get(field_id))
        if field.reference is not None:
            payload = self._submit("GET", f"{mapping.endpoint}{key}/")
            return value_text(self._kn(field.reference, payload.get(field.native)))
        payload = self._submit("GET", f"{mapping.endpoint}{key}/")
        if field.values:
            # Only the flags that were sent: another one can be the owner's.
            flags = _flags(mapping, field_id, json.loads(intended))
            held = [flag.values[0] for flag in flags if payload.get(flag.native) is True]
            return value_text(held if len(held) > 1 else next(iter(held), None))
        return value_text(plain(payload.get(field.native)))

    def current(self, resource: str, key: str, field_id: str, shown: str) -> str:
        mapping = self._mapping(resource)
        if field_id in mapping.metadata:
            return value_text(metadata_fields(self._metadata(mapping, key)).get(field_id))
        payload = self._submit("GET", f"{mapping.endpoint}{key}/")
        link = native_links(mapping, payload).get(field_id)
        if link is None:
            return value_text(native_values(mapping, payload).get(field_id))
        stated = value_text(link.document())
        kn_id = self._kn(link.resource, link.key)
        # The plan shows the counterpart key of an object that this apply may have bound since.
        return stated if kn_id is None or stated == shown else value_text(kn_id)

    def moved(self, binding: Binding) -> bool:
        mapping = self._mapping(binding.resource)
        if binding.resource not in MOVABLE:
            return False
        payload = self._submit("GET", f"{mapping.endpoint}{binding.counterpart_key}/")
        subject, links = native_subject(mapping, payload), native_links(mapping, payload)
        return is_moved(binding, subject, links, lambda link: self._kn(link.resource, link.key))

    def exists(self, resource: str, key: str) -> bool:
        try:
            self._submit("GET", f"{self._mapping(resource).endpoint}{key}/")
        except GoneError:
            return False
        return True

    def find(self, resource: str, body: dict[str, object], kn_id: str) -> tuple[str, ...]:
        """Objects that the create `body` may have made: equal list filters, and no other KN ID."""
        mapping = self._mapping(resource)
        listing = self._adapter.operation(resource, "list")
        filters = _filters(body, () if listing is None else listing.filters)
        if not filters:
            raise ExportError("configuration", "the profile declares no list filter to find it")
        found = []
        for key in self._keys(mapping.endpoint, filters):
            if mapping.binding == "metadata" and mapping.model is not None:
                held = _copy(self._stored(mapping.model, key).get("kn")).get("kn_id")
                if held is not None and held != kn_id:
                    continue
            found.append(key)
        return tuple(found)

    def metadata(self, model: str, key: str, kn_id: str, version: str) -> None:
        self._merge(model, key, "kn", {"binding_version": version, "kn_id": kn_id})

    def _merge_metadata(
        self, mapping: ResourceMapping, key: str, fields: dict[str, object]
    ) -> None:
        if mapping.model is None:
            raise ExportError("configuration", "this resource has no metadata")
        self._merge(mapping.model, key, "fields", fields)

    def _merge(self, model: str, key: str, name: str, values: dict[str, object]) -> None:
        """Change one key of KN. InvenTree keeps the keys that a call does not send, so what the owner
        or a plugin stores beside it stays as it is."""
        held = {**_copy(self._stored(model, key).get(name)), **values}
        path = METADATA_PATH.format(model=model, key=key)
        self._submit("PATCH", path, {"metadata": {name: json_value(held)}})

    def _metadata(self, mapping: ResourceMapping, key: str) -> dict[str, object]:
        if mapping.model is None:
            raise ExportError("configuration", "this resource has no metadata")
        return self._stored(mapping.model, key)

    def _stored(self, model: str, key: str) -> dict[str, object]:
        payload = self._submit("GET", METADATA_PATH.format(model=model, key=key))
        held = payload.get("metadata") if isinstance(payload, dict) else None
        if isinstance(held, dict):
            return dict(held)
        return dict(payload) if isinstance(payload, dict) else {}

    def _mapping(self, resource: str) -> ResourceMapping:
        mapping = self._adapter.resource(resource)
        if mapping is None:
            raise ExportError("configuration", "the plan names a resource the profile does not map")
        return mapping

    def _pk(self, resource: str, kn_id: object) -> int:
        if not isinstance(kn_id, str):
            raise ExportError("reference", "the plan names an object that is not bound")
        found = self.keys.get((resource, kn_id, ""))
        if found is None or not found.isdecimal():
            raise ExportError("reference", "the plan names an object that is not bound")
        return int(found)

    def _kn(self, resource: str, pk: object) -> str | None:
        text = str(pk)
        for (found, kn_id, _series), key in self.keys.items():
            if found == resource and key == text:
                return kn_id
        return None

    def _keys(self, endpoint: str, filters: dict[str, str | int]) -> list[str]:
        keys: list[str] = []
        while True:
            query: dict[str, str | int] = {**filters, "limit": _PAGE, "offset": len(keys)}
            try:
                page = parse(self._connection.get(endpoint, query).body)
            except InstanceError as error:
                if not filters.keys().isdisjoint(_named(error) or ()):
                    # A filter names an object that is gone, and what belongs to it is gone too.
                    return []
                raise ExportError(error.code, error.hint) from error
            keys.extend(str(item["pk"]) for item in page.items)
            if page.last or not page.items or len(keys) >= page.count:
                return keys

    def _submit(
        self, method: str, path: str, body: dict[str, object] | None = None
    ) -> dict[str, object]:
        try:
            reply = self._connection.submit(method, path, body)
        except InstanceError as error:
            if error.http_status == _ABSENT:
                raise GoneError(error.code, error.hint) from error
            if (named := _named(error)) is not None:
                raise RefusedError(error.code, error.hint, named) from error
            raise ExportError(error.code, error.hint) from error
        payload = document(reply.body) if reply.body else {}
        if not isinstance(payload, dict):
            raise ExportError("payload_invalid", "the instance did not answer with an object")
        return {str(key): value for key, value in payload.items()}


def _named(error: InstanceError) -> tuple[str, ...] | None:
    """The fields that a refusal of values names, or None when this failure is another one."""
    return named_fields(error.answer) if error.http_status == BAD_REQUEST else None


def _field(mapping: ResourceMapping, field_id: str) -> FieldMapping | None:
    """The native field of `field_id`, or the first of its flags."""
    return next((item for item in mapping.fields if item.field_id == field_id), None)


def _flags(mapping: ResourceMapping, field_id: str, value: object) -> list[FieldMapping]:
    """The flags of `field_id` that stand for the value, or for the values of a list."""
    return [
        item
        for item in mapping.fields
        if item.field_id == field_id and any(role in item.values for role in members(value))
    ]


def _filters(body: dict[str, object], names: tuple[str, ...]) -> dict[str, str | int]:
    """The body's values for the declared list filters, as a query states them."""
    found: dict[str, str | int] = {}
    for name in names:
        value = body.get(name)
        if isinstance(value, bool):
            found[name] = "true" if value else "false"
        elif isinstance(value, Decimal):
            found[name] = decimal_text(value)
        elif isinstance(value, (str, int)) and value != "":
            found[name] = value
    return found


def _copy(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        return {}
    return {str(key): item for key, item in value.items()}
