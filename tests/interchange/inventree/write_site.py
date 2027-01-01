"""A scripted InvenTree that accepts writes, for apply tests over the real HTTP writer.

Objects live per endpoint of the adapter profile. A test plants answers with `fail`: each planted
answer is used once by the first request that it matches.
"""

import json
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl

import httpx
import pytest

from kn.interchange.inventree import session
from kn.interchange.inventree.instance import Instance
from kn.interchange.inventree.profiles import InventreeProfile

TOKEN = "inv-write-token"
_METADATA = "/api/metadata/"
_PARAMETERS = "/api/parameter/"
_COMPANIES = "/api/company/"
_BREAKS = "/api/company/price-break/"
_TEMPLATES = "/api/parameter/template/"
# The longest text that InvenTree takes, by endpoint and field.
_LENGTHS = {_TEMPLATES: {"name": 100, "units": 25}, _PARAMETERS: {"data": 500}}
# The units that the instance knows. Its owner can add others.
UNITS = frozenset({"", "V", "mV", "A", "K"})
# What each of these names, which InvenTree refuses when it is not there and deletes together with it.
_PARENTS = {
    _BREAKS: ("part", "/api/company/part/"),
    _PARAMETERS: ("template", _TEMPLATES),
}
# The company that a part names, and the flag without which InvenTree does not find that company.
_FLAGGED = {
    "/api/company/part/manufacturer/": ("manufacturer", "is_manufacturer"),
    "/api/company/part/": ("supplier", "is_supplier"),
}

type Json = dict[str, Any]


@dataclass
class Planted:
    method: str
    path: str
    status: int
    headers: dict[str, str] = field(default_factory=dict)
    # Planted after the server did the work, as a reply lost on the way back.
    after: bool = False
    body: object = field(default_factory=lambda: {"detail": "planted"})
    # An answer that is not JSON, such as the page of a proxy.
    text: str | None = None
    # How many matching requests pass before this one.
    skip: int = 0

    def response(self) -> httpx.Response:
        if self.text is not None:
            return httpx.Response(self.status, content=iter([self.text.encode("ascii")]))
        return _json(self.body, self.status, self.headers)


class WriteSite:
    """Answers list, retrieve, create, update and metadata calls like InvenTree 1.7.6."""

    def __init__(self, adapter: InventreeProfile) -> None:
        self.endpoints = {item.endpoint: item.model for item in adapter.resources}
        self.objects: dict[str, dict[int, Json]] = {path: {} for path in self.endpoints}
        self.metadata: dict[tuple[str, int], Json] = {}
        self.requests: list[tuple[str, str]] = []
        self.planted: list[Planted] = []
        self.token = TOKEN
        self.defaults: dict[str, Json] = {"/api/company/": {"is_supplier": True}}
        self.units = set(UNITS)
        # Text fields as DRF stores them: surrounding whitespace is trimmed.
        self.trimmed = True
        self._next = 1

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            session.httpx, "HTTPTransport", lambda **_options: httpx.MockTransport(self)
        )
        monkeypatch.setattr(session.ssl, "create_default_context", lambda cafile: None)

    def fail(self, method: str, path: str, status: int, **options: Any) -> None:
        self.planted.append(Planted(method, path, status, **options))

    def created(self, endpoint: str) -> list[Json]:
        return list(self.objects[endpoint].values())

    def delete(self, endpoint: str, key: int) -> None:
        """The owner deletes an object, and InvenTree what belongs to it."""
        del self.objects[endpoint][key]
        self.metadata.pop((str(self.endpoints[endpoint]), key), None)
        for child, (native, parent) in _PARENTS.items():
            if parent == endpoint:
                for pk in [pk for pk, row in self.objects[child].items() if row[native] == key]:
                    self.delete(child, pk)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        method, path = request.method, request.url.path
        self.requests.append((method, path))
        if request.headers.get("Authorization") != f"Token {self.token}":
            return _json({"detail": "Invalid token."}, 401)
        planted = self._planted(method, path)
        if planted is not None and not planted.after:
            return planted.response()
        answer = self._answer(method, path, request)
        if planted is not None:
            return planted.response()
        return answer

    def _planted(self, method: str, path: str) -> Planted | None:
        for item in self.planted:
            # A create names its endpoint, which can be the start of another one.
            matched = path == item.path if method == "POST" else path.startswith(item.path)
            if item.method == method and matched and item.skip:
                item.skip -= 1
            elif item.method == method and matched:
                self.planted.remove(item)
                return item
        return None

    def _answer(self, method: str, path: str, request: httpx.Request) -> httpx.Response:
        if path.startswith(_METADATA):
            return self._metadata(method, path, request)
        endpoint, key = self._split(path)
        rows = self.objects[endpoint]
        writes = method in {"POST", "PATCH"}
        if writes and endpoint == _PARAMETERS and isinstance(_body(request).get("data"), bool):
            return _json({"data": ["Not a valid string."]}, 400)
        if writes and (refused := self._unflagged(endpoint, _body(request))):
            return _json(refused, 400)
        if method == "POST" and (refused := self._misplaced(endpoint, _body(request))):
            return _json(refused, 400)
        if writes and (refused := self._unfit(endpoint, key, _body(request))):
            return _json(refused, 400)
        if key is None and method == "GET":
            return self._list(endpoint, dict(parse_qsl(request.url.query.decode("ascii"))))
        if key is None and method == "POST":
            body = {**self.defaults.get(endpoint, {}), **self._stored(_body(request), endpoint)}
            row = {**body, "pk": self._next}
            rows[self._next] = row
            self._next += 1
            return _json(row, 201)
        if key not in rows:
            return _json({"detail": "Not found."}, 404)
        if method == "PATCH":
            rows[key].update(self._stored(_body(request), endpoint))
        return _json(rows[key])

    def _unflagged(self, endpoint: str, body: Json) -> Json | None:
        native, flag = _FLAGGED.get(endpoint, ("", ""))
        if native not in body or self.objects[_COMPANIES].get(body[native], {}).get(flag) is True:
            return None
        return {native: [f'Invalid pk "{body[native]}" - object does not exist.']}

    def _misplaced(self, endpoint: str, body: Json) -> Json | None:
        """A create without its parent, a text that is too long, or a second object where one can be:
        a price break of one part and quantity, a template of one name, a parameter of one object."""
        native, parent = _PARENTS.get(endpoint, ("", ""))
        if native and body.get(native) not in self.objects[parent]:
            return {native: [f'Invalid pk "{body.get(native)}" - object does not exist.']}
        same = {name: _text(body.get(name)) for name in ("part", "quantity")}
        if endpoint == _BREAKS and any(_matches(row, same) for row in self.created(_BREAKS)):
            return {"non_field_errors": ["The fields part, quantity must make a unique set."]}
        for name, limit in _LENGTHS.get(endpoint, {}).items():
            if len(_text(body.get(name)).strip()) > limit:
                return {name: [f"Ensure this field has no more than {limit} characters."]}
        if endpoint == _TEMPLATES and _upper(body) in map(_upper, self.created(_TEMPLATES)):
            return {"name": ["Parameter template name must be unique"]}
        place = {name: _text(body.get(name)) for name in ("template", "model_type", "model_id")}
        if endpoint == _PARAMETERS and any(_matches(row, place) for row in self.created(endpoint)):
            hint = "The fields model_type, model_id, template must make a unique set."
            return {"non_field_errors": [hint]}
        return None

    def _unfit(self, endpoint: str, key: int | None, body: Json) -> Json | None:
        """A unit that the instance does not know, or a value that its template does not take."""
        stated = key is None or "units" in body
        if endpoint == _TEMPLATES and stated and _text(body.get("units")) not in self.units:
            return {"units": ["Invalid physical unit"]}
        if endpoint != _PARAMETERS or "data" not in body:
            return None
        row = body if key is None else self.objects[endpoint].get(key, {})
        template = self.objects[_TEMPLATES].get(row.get("template"), {})
        data = _text(body["data"])
        choices = [item.strip() for item in _text(template.get("choices")).split(",")]
        if choices != [""] and data not in choices:
            return {"data": ["Invalid choice for parameter value"]}
        held = [
            item["data"]
            for pk, item in self.objects[endpoint].items()
            if pk != key and item["template"] == row.get("template")
        ]
        if template.get("unique") and data in held:
            return {"data": ["Parameter value must be unique"]}
        return None

    def _stored(self, body: Json, endpoint: str) -> Json:
        if endpoint == _PARAMETERS and "data" in body:
            # A text field, so a number comes back as its text.
            body = {**body, "data": _text(body["data"])}
        if not self.trimmed:
            return body
        return {
            name: value.strip() if isinstance(value, str) else value for name, value in body.items()
        }

    def _list(self, endpoint: str, query: dict[str, str]) -> httpx.Response:
        filters = {name: value for name, value in query.items() if name not in {"limit", "offset"}}
        native, parent = _PARENTS.get(endpoint, ("", ""))
        if native in filters and int(filters[native]) not in self.objects[parent]:
            hint = "Select a valid choice. That choice is not one of the available choices."
            return _json({native: [hint]}, 400)
        found = [row for row in self.objects[endpoint].values() if _matches(row, filters)]
        offset, limit = int(query.get("offset", "0")), int(query.get("limit", "100"))
        page = found[offset : offset + limit]
        more = offset + limit < len(found)
        return _json({"count": len(found), "next": "more" if more else None, "results": page})

    def _metadata(self, method: str, path: str, request: httpx.Request) -> httpx.Response:
        model, key = path.removeprefix(_METADATA).strip("/").split("/")
        slot = (model, int(key))
        endpoint = next(path for path, name in self.endpoints.items() if name == model)
        if slot[1] not in self.objects[endpoint]:
            return _json({"detail": "Not found."}, 404)
        if method == "PATCH":
            # InvenTree merges the keys of a call. A JSON store keeps a number as a number: only a
            # decimal column answers with text.
            sent = json.loads(request.content)["metadata"]
            self.metadata[slot] = {**self.metadata.get(slot, {}), **sent}
        return _json({"metadata": self.metadata.get(slot, {})})

    def _split(self, path: str) -> tuple[str, int | None]:
        for endpoint in sorted(self.endpoints, key=len, reverse=True):
            if path == endpoint:
                return endpoint, None
            rest = path.removeprefix(endpoint)
            if path.startswith(endpoint) and rest.rstrip("/").isdecimal():
                return endpoint, int(rest.rstrip("/"))
        raise AssertionError(f"no endpoint for {path}")


def instance(tmp_path: Path) -> Instance:
    token = tmp_path / "token"
    token.write_text(TOKEN + "\n", encoding="utf-8")
    token.chmod(0o600)
    return Instance(
        instance_id="fixture",
        source_id="microelectronics:fixture",
        url="https://inventree.example.com:8443",
        ca_file=tmp_path / "ca.crt",
        token_file=token,
        timeout_seconds=5,
        max_response_bytes=1_000_000,
        retention_days=30,
        config_sha256="0" * 64,
    )


def _matches(row: Json, filters: dict[str, str]) -> bool:
    return all(_text(row.get(name)) == value for name, value in filters.items())


def _upper(template: Json) -> str:
    """The name of a template as a comparison without case sees it."""
    return _text(template.get("name")).strip().upper()


def _text(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return "" if value is None else str(value)


def _body(request: httpx.Request) -> Json:
    loaded = json.loads(request.content, parse_float=Decimal)
    assert isinstance(loaded, dict)
    return loaded


def _json(
    value: object, status: int = 200, headers: dict[str, str] | None = None
) -> httpx.Response:
    return httpx.Response(
        status,
        headers={"Content-Type": "application/json", **(headers or {})},
        content=iter([json.dumps(value, default=_decimal).encode("ascii")]),
    )


def _decimal(value: object) -> str:
    if isinstance(value, Decimal):
        return format(value, "f")
    raise TypeError(type(value))
