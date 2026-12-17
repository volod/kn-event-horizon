"""Normalize an InvenTree OpenAPI document into schema facts for the exchanged resources.

Only the resources that the adapter may exchange are kept, so an endpoint of a plugin or of an
order module never looks like drift. Descriptions are left out: the server translates them. Field
IDs are the wire names, so a rename shows as a removal.
"""

import json
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, NamedTuple

from pydantic import ValidationError

from kn.interchange.evolution.facts_model import (
    ApiField,
    ApiFilter,
    ApiOperation,
    ApiResource,
    SchemaSnapshot,
)

Json = dict[str, Any]

ITEM_SUFFIX = "{id}/"
JSON_MEDIA = "application/json"
PAGE_PARAMETERS = frozenset({"limit", "offset"})
# Ref chains in a valid document are short. The bound stops a cycle.
MAX_REFS = 16
ANY = "any"


class SchemaError(ValueError):
    """The document is not an OpenAPI description of the InvenTree API."""


@dataclass(frozen=True)
class ResourcePath:
    """Where the target release lists a resource, and the component that describes one object.

    The component finds the resource again when a release moves the endpoint.
    """

    collection: str
    component: str


# docs/design/integrations/inventree.md#resource-mapping
RESOURCES: dict[str, ResourcePath] = {
    "attachment": ResourcePath("/api/attachment/", "Attachment"),
    "company": ResourcePath("/api/company/", "Company"),
    "manufacturer_part": ResourcePath("/api/company/part/manufacturer/", "ManufacturerPart"),
    "parameter": ResourcePath("/api/parameter/", "Parameter"),
    "parameter_template": ResourcePath("/api/parameter/template/", "ParameterTemplate"),
    "part": ResourcePath("/api/part/", "Part"),
    "part_category": ResourcePath("/api/part/category/", "Category"),
    "stock_item": ResourcePath("/api/stock/", "StockItem"),
    "stock_location": ResourcePath("/api/stock/location/", "Location"),
    "supplier_part": ResourcePath("/api/company/part/", "SupplierPart"),
    "supplier_price_break": ResourcePath("/api/company/price-break/", "SupplierPriceBreak"),
    "tag": ResourcePath("/api/tag/", "Tag"),
}
# The generic metadata endpoint holds the KN binding of an object. Its schema declares no body.
METADATA = "metadata"
METADATA_PATH = "/api/metadata/{model}/{id}/"


class _Type(NamedTuple):
    type: str
    format: str | None = None
    nullable: bool = False
    enum: tuple[str, ...] = ()


def normalize(document: Any) -> SchemaSnapshot:
    """The schema facts of the exchanged resources, without a digest."""
    try:
        reader = _Reader(document)
        resources = tuple(reader.resources())
        version = str(document["info"]["version"])
    except (AttributeError, KeyError, TypeError, ValidationError) as error:
        raise SchemaError("the OpenAPI document has an unexpected shape") from error
    if not version.isdecimal() or not any(item.resource != METADATA for item in resources):
        raise SchemaError("the OpenAPI document does not describe the InvenTree API")
    return SchemaSnapshot(api_version=version, resources=resources)


class _Reader:
    def __init__(self, document: Json) -> None:
        self._paths: Json = document["paths"]
        self._components: Json = document["components"]["schemas"]

    def resources(self) -> Iterator[ApiResource]:
        places = {name: self._collection(path) for name, path in RESOURCES.items()}
        paths = {
            name: (place, place + ITEM_SUFFIX)
            for name, place in places.items()
            if place is not None
        }
        for name, (collection, item) in sorted({**paths, METADATA: ("", METADATA_PATH)}.items()):
            calls = (
                ("list", collection, "get"),
                ("retrieve", item, "get"),
                ("create", collection, "post"),
                ("update", item, "patch"),
            )
            operations = tuple(
                self._operation(operation, path, method)
                for operation, path, method in calls
                if method in self._paths.get(path, {})
            )
            if operations:
                yield ApiResource(resource=name, operations=operations)

    def _collection(self, known: ResourcePath) -> str | None:
        """The path that lists the component: the known one, or the only other one."""
        listing = [
            path
            for path, calls in sorted(self._paths.items())
            if "get" in calls and self._listed(calls["get"]) == known.component
        ]
        if known.collection in listing:
            return known.collection
        if len(listing) == 1:
            return listing[0]
        return known.collection if known.collection in self._paths else None

    def _listed(self, call: Json) -> str | None:
        item = self._item(self._response(call))
        reference: str | None = None if item is None else item.get("$ref")
        return None if reference is None else reference.rpartition("/")[2]

    def _operation(self, operation: str, path: str, method: str) -> ApiOperation:
        call: Json = self._paths[path][method]
        query = {q["name"]: q for q in call.get("parameters", ()) if q["in"] == "query"}
        writing = method != "get"
        if writing:
            body = call.get("requestBody", {}).get("content", {}).get(JSON_MEDIA, {}).get("schema")
        else:
            response = self._response(call)
            body = self._item(response) if operation == "list" else response
        return ApiOperation(
            operation=operation,
            method=method.upper(),
            path=path,
            pagination=_pagination(query),
            authentication=_authentication(call.get("security", ())),
            fields=tuple(self._fields(body, writing=writing, creating=operation == "create")),
            filters=tuple(
                self._filter(name, query[name]["schema"])
                for name in sorted(query.keys() - PAGE_PARAMETERS)
            ),
        )

    def _response(self, call: Json) -> Json | None:
        for status in sorted(call["responses"]):
            if status.startswith("2"):
                content = call["responses"][status].get("content", {})
                schema: Json | None = content.get(JSON_MEDIA, {}).get("schema")
                return schema
        return None

    def _item(self, schema: Json | None) -> Json | None:
        """One object of a list response, which is a page or a plain array."""
        if schema is None:
            return None
        resolved = self._resolve(schema)
        results = resolved.get("properties", {}).get("results", resolved)
        item: Json | None = results.get("items")
        return item

    def _fields(self, body: Json | None, *, writing: bool, creating: bool) -> Iterator[ApiField]:
        """A response leaves out write-only fields. Read-only is a fact of a request only."""
        if body is None:
            return
        component = self._resolve(body)
        required = set(component.get("required", ()))
        for name, schema in sorted(component.get("properties", {}).items()):
            if not writing and schema.get("writeOnly"):
                continue
            read_only = writing and bool(schema.get("readOnly"))
            needed = name in required and not read_only
            facts = self._type(schema)
            yield ApiField(
                name=name,
                type=facts.type,
                format=facts.format,
                required=needed,
                required_on_create=needed and creating,
                read_only=read_only,
                nullable=facts.nullable,
                enum=facts.enum,
            )

    def _filter(self, name: str, schema: Json) -> ApiFilter:
        facts = self._type(schema)
        return ApiFilter(name=name, type=facts.type, enum=facts.enum)

    def _resolve(self, schema: Json) -> Json:
        for _ in range(MAX_REFS):
            reference = schema.get("$ref")
            if reference is None:
                return schema
            schema = self._components[reference.rpartition("/")[2]]
        raise SchemaError("the OpenAPI document has a reference cycle")

    def _type(self, schema: Json, depth: int = 0) -> _Type:
        """The wire type behind references and combined schemas."""
        if depth > MAX_REFS:
            raise SchemaError("the OpenAPI document has a reference cycle")
        schema = self._resolve(schema)
        nullable = bool(schema.get("nullable"))
        branches = [
            self._type(branch, depth + 1)
            for keyword in ("allOf", "oneOf", "anyOf")
            for branch in schema.get(keyword, ())
            if not _blank(branch)
        ]
        if branches:
            return _combined(branches, nullable=nullable)
        values = schema.get("enum", ())
        enum = tuple(sorted(_text(value) for value in values if value is not None))
        declared = schema.get("type", "string" if enum else ANY)
        types = [declared] if isinstance(declared, str) else sorted(declared)
        nullable = nullable or "null" in types or None in values
        name = "|".join(item for item in types if item != "null") or ANY
        if values and not enum:
            name = "null"
        form = schema.get("format")
        if name == "array":
            form = self._type(schema.get("items", {}), depth + 1).type
        return _Type(name, form, nullable, enum)


def _blank(branch: Json) -> bool:
    """The branch that only allows an empty string beside a formatted one."""
    return branch.get("type") == "string" and branch.get("maxLength") == 0


def _combined(branches: list[_Type], *, nullable: bool) -> _Type:
    """One type for the branches of a combined schema; a null branch makes it nullable."""
    typed = [item for item in branches if item.type != "null"]
    # A closed set stays closed only when every branch is one.
    closed = all(item.enum for item in typed)
    return _Type(
        "|".join(sorted({item.type for item in typed})) or ANY,
        "|".join(sorted({item.format for item in typed if item.format})) or None,
        nullable or any(item.nullable for item in branches),
        tuple(sorted({value for item in typed for value in item.enum})) if closed else (),
    )


def _text(value: object) -> str:
    return value if isinstance(value, str) else json.dumps(value)


def _pagination(query: Json) -> str | None:
    if not query.keys() >= PAGE_PARAMETERS:
        return None
    return "limit_offset_required" if query["limit"].get("required") else "limit_offset"


def _authentication(security: list[Json]) -> str | None:
    """The accepted schemes with their scopes. OAuth2 scopes name the roles a call needs."""
    schemes = sorted(
        f"{scheme}({' '.join(sorted(scopes))})" if scopes else scheme
        for option in security
        for scheme, scopes in option.items()
    )
    return " | ".join(schemes) or None
