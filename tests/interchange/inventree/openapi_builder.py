"""A small OpenAPI document with the shape that InvenTree generates."""

import copy
from typing import Any

from kn.interchange.inventree.openapi import METADATA_PATH, RESOURCES

Json = dict[str, Any]

SECURITY = [{"tokenAuth": []}, {"oauth2": ["r:view:part", "r:add:part"]}]
PAGING = [
    {"in": "query", "name": "limit", "required": True, "schema": {"type": "integer"}},
    {"in": "query", "name": "offset", "schema": {"type": "integer"}},
]
COMPANY: Json = {
    "type": "object",
    "properties": {
        "pk": {"type": "integer", "readOnly": True},
        "name": {"type": "string", "description": "Company name"},
        "website": {
            "oneOf": [{"type": "string", "format": "uri"}, {"type": "string", "maxLength": 0}]
        },
        "email": {"type": "string", "format": "email", "nullable": True},
        "kind": {"oneOf": [{"$ref": "#/components/schemas/KindEnum"}, {"enum": [None]}]},
        "level": {"allOf": [{"$ref": "#/components/schemas/LevelEnum"}], "readOnly": True},
        "tags": {"type": "array", "items": {"type": "string"}},
        "duplicate": {"type": "object", "writeOnly": True},
    },
    "required": ["pk", "name"],
}


def _ref(name: str) -> Json:
    return {"$ref": f"#/components/schemas/{name}"}


def _content(schema: Json) -> Json:
    return {"content": {"application/json": {"schema": schema}}}


def document(api_version: str = "570") -> Json:
    """Every exchanged resource with one generic component, and a detailed Company."""
    paths: Json = {}
    schemas: Json = {
        "KindEnum": {"type": "string", "enum": ["maker", "shop"]},
        "LevelEnum": {"type": "integer", "enum": [2, 1]},
    }
    for path in RESOURCES.values():
        item, page = path.component, f"Paginated{path.component}List"
        schemas[item] = copy.deepcopy(COMPANY)
        schemas[page] = {"properties": {"results": {"type": "array", "items": _ref(item)}}}
        one = {"security": SECURITY, "responses": {"200": _content(_ref(item))}}
        paths[path.collection] = {
            "get": {
                "security": SECURITY,
                "parameters": [
                    *PAGING,
                    {"in": "query", "name": "tag_name", "schema": {"type": "string"}},
                ],
                "responses": {"200": _content(_ref(page))},
            },
            "post": {"security": SECURITY, "requestBody": _content(_ref(item)), **one},
        }
        paths[path.collection + "{id}/"] = {
            "get": one,
            "patch": {"requestBody": _content(_ref(item)), **one},
        }
    paths[METADATA_PATH] = {"get": {"responses": {"200": {"description": "No response body"}}}}
    return {"info": {"version": api_version}, "paths": paths, "components": {"schemas": schemas}}
