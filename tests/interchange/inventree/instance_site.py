"""A scripted InvenTree that answers from the recorded results of the target release.

Tests edit `objects` and `metadata` as a person would edit the instance. `requests` holds every
path that KN asked for.
"""

import copy
import json
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from kn.interchange.inventree import session

Json = dict[str, Any]
Handler = Callable[[httpx.Request], httpx.Response]

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "inventree"
RECORDED = json.loads((FIXTURES / "import-570.json").read_text(encoding="ascii"))
OPENAPI = json.loads((FIXTURES / "openapi-570.json").read_text(encoding="ascii"))
TOKEN = "inv-fixture-0001"
ENDPOINTS = {
    "/api/company/": "company",
    "/api/company/part/manufacturer/": "manufacturer_part",
    "/api/company/part/": "supplier_part",
    "/api/company/price-break/": "supplier_price_break",
    "/api/parameter/template/": "parameter_template",
    "/api/parameter/": "parameter",
    "/api/attachment/": "attachment",
    "/api/part/": "part",
    "/api/part/category/": "part_category",
    "/api/tag/": "tag",
}
MODELS = {
    "company": "company",
    "manufacturerpart": "manufacturer_part",
    "supplierpart": "supplier_part",
    "part": "part",
    "attachment": "attachment",
    "parameter": "parameter",
}
# InvenTree 1.7.6 omits tags on parts and supplier parts unless the request asks for them.
TAGGED = frozenset({"part", "supplier_part"})


class InstanceSite:
    def __init__(self) -> None:
        self.root: Json = dict(RECORDED["server"])
        self.openapi: Json = copy.deepcopy(OPENAPI)
        self.objects: dict[str, list[Json]] = copy.deepcopy(RECORDED["resources"])
        self.metadata: dict[tuple[str, int], Json] = {}
        self.requests: list[httpx.Request] = []
        # Runs before a request is answered: an edit in the middle of a listing, or a failure.
        self.before: Callable[[httpx.Request], httpx.Response | None] = lambda _request: None
        # The real time of a change, where the text of `updated` does not give the order.
        self.order: Callable[[str, Json], Any] = lambda _resource, _item: None

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            session.httpx, "HTTPTransport", lambda **_options: httpx.MockTransport(self)
        )
        monkeypatch.setattr(session.ssl, "create_default_context", lambda cafile: None)

    def one(self, resource: str, pk: int) -> Json:
        return next(item for item in self.objects[resource] if item["pk"] == pk)

    def delete(self, resource: str, pk: int) -> None:
        self.objects[resource].remove(self.one(resource, pk))

    def add(self, resource: str, like: int, **changes: Any) -> Json:
        item = {
            **copy.deepcopy(self.one(resource, like)),
            "pk": max(item["pk"] for item in self.objects[resource]) + 1,
            **changes,
        }
        self.objects[resource].append(item)
        return item

    def paths(self) -> Counter[str]:
        return Counter(request.url.path for request in self.requests)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        planted = self.before(request)
        if planted is not None:
            return planted
        path = request.url.path
        if path == "/api/":
            return _json(self.root)
        if request.headers.get("Authorization") != f"Token {TOKEN}":
            return _json({"detail": "Invalid token."}, 401)
        if path == "/api/schema/":
            return _json(self.openapi)
        if path.startswith("/api/metadata/"):
            model, key = path.removeprefix("/api/metadata/").strip("/").split("/")
            resource = MODELS[model]
            if any(item["pk"] == int(key) for item in self.objects[resource]):
                return _json({"metadata": self.metadata.get((resource, int(key)), {})})
            return _json({"detail": "No object matches the given query."}, 404)
        if path in ENDPOINTS:
            return self._page(ENDPOINTS[path], request)
        parent, _, key = path.rstrip("/").rpartition("/")
        resource = ENDPOINTS[parent + "/"]
        for item in self.objects[resource]:
            if item["pk"] == int(key):
                return _json(_shown(resource, item, request))
        return _json({"detail": "No object matches the given query."}, 404)

    def _page(self, resource: str, request: httpx.Request) -> httpx.Response:
        query = request.url.params
        items = list(self.objects[resource])
        if ordering := query.get("ordering"):
            field = ordering.lstrip("-")
            items.sort(
                key=lambda item: self.order(resource, item) or item[field],
                reverse=ordering[0] == "-",
            )
        start, size = int(query["offset"]), int(query["limit"])
        more = start + size < len(items)
        following = str(request.url.copy_set_param("offset", str(start + size))) if more else None
        page = {
            "count": len(items),
            "next": following,
            "results": [_shown(resource, item, request) for item in items[start : start + size]],
        }
        return _json(page)


def _shown(resource: str, item: Json, request: httpx.Request) -> Json:
    shown = dict(item)
    if resource in TAGGED and request.url.params.get("tags") != "true":
        shown.pop("tags", None)
    return shown


def _json(value: Any, status: int = 200) -> httpx.Response:
    body = json.dumps(value).encode("ascii")
    # A streamed body, as the network gives it.
    headers = {"Content-Type": "application/json"}
    return httpx.Response(status, headers=headers, content=iter([body]))
