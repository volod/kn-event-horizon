"""InvenTree writes for an approved plan. Reads and writes use the instance connection."""

import json
from decimal import Decimal

from kn.interchange.inventree.export.errors import ExportError
from kn.interchange.inventree.imports.pages import document
from kn.interchange.inventree.mapping import FieldMapping, ResourceMapping
from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.inventree.session import Connection, InstanceError
from kn.interchange.ledger.keys import value_text
from kn.supply.rows import decimal_text

_METADATA = "/api/metadata/{model}/{key}/"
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
        field = _field(mapping, field_id)
        parsed = json.loads(value)
        if field is not None and field.reference is not None:
            sent = self._pk(field.reference, parsed)
            self._submit("PATCH", f"{mapping.endpoint}{key}/", {field.native: sent})
            return
        if field is None or field_id in mapping.metadata:
            self._merge_metadata(mapping, key, {field_id: parsed})
            return
        sent = True if field.values else parsed
        self._submit("PATCH", f"{mapping.endpoint}{key}/", {field.native: sent})

    def read(self, resource: str, key: str, field_id: str) -> str:
        mapping = self._mapping(resource)
        field = _field(mapping, field_id)
        if field_id in mapping.metadata or field is None:
            payload = self._metadata(mapping, key)
            return value_text(_plain(_metadata_value(payload, field_id)))
        if field.reference is not None:
            payload = self._submit("GET", f"{mapping.endpoint}{key}/")
            return value_text(self._kn(field.reference, payload.get(field.native)))
        payload = self._submit("GET", f"{mapping.endpoint}{key}/")
        return value_text(_plain(_interchange(field, payload.get(field.native))))

    def metadata(self, model: str, key: str, kn_id: str, version: str) -> None:
        body = self._stored(model, key)
        kn = _copy(body.get("kn"))
        kn.update({"binding_version": version, "kn_id": kn_id})
        body["kn"] = kn
        self._submit("PATCH", _METADATA.format(model=model, key=key), {"metadata": body})

    def _merge_metadata(
        self, mapping: ResourceMapping, key: str, fields: dict[str, object]
    ) -> None:
        if mapping.model is None:
            raise ExportError("configuration", "this resource has no metadata")
        body = self._stored(mapping.model, key)
        stored = _copy(body.get("fields"))
        stored.update(fields)
        body["fields"] = stored
        self._submit("PATCH", _METADATA.format(model=mapping.model, key=key), {"metadata": body})

    def _metadata(self, mapping: ResourceMapping, key: str) -> dict[str, object]:
        if mapping.model is None:
            raise ExportError("configuration", "this resource has no metadata")
        return self._stored(mapping.model, key)

    def _stored(self, model: str, key: str) -> dict[str, object]:
        payload = self._submit("GET", _METADATA.format(model=model, key=key))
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

    def _submit(
        self, method: str, path: str, body: dict[str, object] | None = None
    ) -> dict[str, object]:
        try:
            reply = self._connection.submit(method, path, body)
        except InstanceError as error:
            raise ExportError(error.code, error.hint) from error
        payload = document(reply.body) if reply.body else {}
        if not isinstance(payload, dict):
            raise ExportError("payload_invalid", "the instance did not answer with an object")
        return {str(key): value for key, value in payload.items()}


def _field(mapping: ResourceMapping, field_id: str) -> FieldMapping | None:
    return next((item for item in mapping.fields if item.field_id == field_id), None)


def _interchange(field: FieldMapping, value: object) -> object:
    if field.values:
        return field.values[0] if value is True else None
    return value


def _metadata_value(payload: dict[str, object], field_id: str) -> object:
    fields = payload.get("fields")
    if isinstance(fields, dict):
        return fields.get(field_id)
    return None


def _copy(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        return {}
    return {str(key): item for key, item in value.items()}


def _plain(value: object) -> object:
    """A decimal travels as text, which is how the interchange contract stores one."""
    if isinstance(value, Decimal):
        return decimal_text(value)
    return value
