"""Fetch the API root and the OpenAPI schema of one InvenTree instance over verified HTTPS.

The root is read without the token. The token is sent only to a host that answers as InvenTree.
Every failure has one of the declared ingestion error codes.
"""

import json
import ssl
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from types import TracebackType
from typing import Any, Protocol, Self
from urllib.parse import urlencode

import httpx

from kn.archive.model import HttpExchange
from kn.engine.http.network import tls_refused
from kn.engine.http.retry import backoff, response_failure, retry_after
from kn.engine.http.robots import AGENT
from kn.engine.outcomes import ErrorCode, RunFailure
from kn.interchange.evolution.facts_model import SchemaSnapshot
from kn.interchange.inventree.access import API_PATH
from kn.interchange.inventree.client import ClientError, read_token
from kn.interchange.inventree.instance import Instance
from kn.interchange.inventree.openapi import JSON_MEDIA, SchemaError, normalize
from kn.interchange.inventree.snapshots import sealed

SCHEMA_PATH = "/api/schema/"
SERVER_NAME = "InvenTree"
# The language is fixed because the server translates the schema's descriptions.
HEADERS = {
    "User-Agent": AGENT,
    "Accept": JSON_MEDIA,
    "Accept-Encoding": "identity",
    "Accept-Language": "en",
}
OK_ONLY = frozenset({200})
OK_OR_ABSENT = frozenset({200, 404})
# A create answers 201. A patch or a read answers 200.
WRITTEN = frozenset({200, 201})
RETRIED = frozenset({"transient_network", "rate_limited"})
# A create that timed out or failed on the server may have landed, so only a refusal before the
# work (429) is sent again. A read or a field update gives the same result when repeated.
REPEATABLE = frozenset({"GET", "PATCH"})
REFUSED = "rate_limited"
BAD_REQUEST = 400
LOCKED = 409
MAX_RETRIES = 4
# A longer Retry-After ends the run; the next one starts after the pause.
MAX_WAIT_SECONDS = 120.0


class Usage(Protocol):
    """The request budget and rate limit of a source run."""

    def reserve(self) -> float: ...
    def received(self, size: int) -> None: ...
    def defer(self, seconds: float) -> None: ...


class InstanceError(RunFailure):
    """A declared error code, and what the operator can check."""

    def __init__(
        self,
        code: ErrorCode,
        hint: str,
        retry_after: float = 0.0,
        http_status: int | None = None,
        answer: bytes = b"",
    ) -> None:
        super().__init__(code)
        self.hint = hint
        self.retry_after = retry_after
        # What the server answered, when it answered.
        self.http_status = http_status
        # What it said about the values that it refused. It can repeat them.
        self.answer = answer


@dataclass(frozen=True)
class Reply:
    """One successful response as it arrived."""

    url: str
    fetched_at: datetime
    exchange: HttpExchange
    body: bytes = field(repr=False)


@dataclass(frozen=True)
class Probe:
    """What an instance says about its API, and the responses that say it."""

    version: str
    api_version: str
    root: Reply
    openapi: Reply

    def snapshot(self) -> SchemaSnapshot:
        """The normalized schema facts with their digest."""
        try:
            snapshot = normalize(_json(self.openapi))
        except SchemaError as error:
            raise InstanceError("payload_invalid", str(error)) from error
        if snapshot.api_version != self.api_version:
            raise InstanceError(
                "payload_invalid", "the API root and the schema name different API versions"
            )
        return sealed(snapshot)


class Connection:
    """One session with an instance: its verified transport, its token and its request budget.

    Without `usage` a request is sent once. With it, each request is reserved in the source's
    budget and rate limit, and a transient failure is retried.
    """

    def __init__(self, instance: Instance, usage: Usage | None = None) -> None:
        self.instance = instance
        self.usage = usage
        try:
            self._token = read_token(instance.token_file)
        except (ClientError, OSError) as error:
            hint = f"check the token file {instance.token_file}"
            raise InstanceError("auth_failed", hint) from error
        try:
            # Without a CA file the system's trust store decides.
            ca_file = None if instance.ca_file is None else str(instance.ca_file)
            self._trust = ssl.create_default_context(cafile=ca_file)
        except OSError as error:
            raise InstanceError("permission_denied", f"check the CA {instance.ca_file}") from error

    def __enter__(self) -> Self:
        # The transport follows no redirect, reads no proxy variable and logs no request.
        self._http = httpx.HTTPTransport(verify=self._trust, trust_env=False)
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self._http.close()

    def get(
        self,
        path: str,
        params: Mapping[str, str | int] | None = None,
        *,
        authenticated: bool = True,
        absent: bool = False,
    ) -> Reply:
        """One GET. `absent` also accepts HTTP 404 as the answer that an object does not exist."""
        url = self.instance.url + path + (f"?{urlencode(params)}" if params else "")
        accepted = OK_OR_ABSENT if absent else OK_ONLY
        return self._send("GET", url, None, authenticated=authenticated, accepted=accepted)

    def submit(self, method: str, path: str, body: Mapping[str, object] | None = None) -> Reply:
        """One JSON write or read. A transient failure is retried when a budget is set."""
        content = (
            None
            if body is None
            else json.dumps(body, ensure_ascii=True, default=_encode).encode("ascii")
        )
        return self._send(
            method, self.instance.url + path, content, authenticated=True, accepted=WRITTEN
        )

    def _send(
        self,
        method: str,
        url: str,
        content: bytes | None,
        *,
        authenticated: bool,
        accepted: frozenset[int],
    ) -> Reply:
        headers = {"Authorization": f"Token {self._token}"} if authenticated else {}
        for retry in range(MAX_RETRIES + 1):
            self._reserve()
            try:
                reply = _exchange(
                    self._http, self.instance, method, url, headers, content, accepted
                )
            except InstanceError as error:
                if self.usage is None or retry == MAX_RETRIES or not _retried(method, error):
                    raise
                self.usage.defer(max(error.retry_after, backoff(retry)))
            else:
                return self._checked(reply, authenticated)
        raise AssertionError("unreachable")

    def _checked(self, reply: Reply, authenticated: bool) -> Reply:
        if self.usage is not None:
            self.usage.received(len(reply.body))
        if authenticated and self._token.encode("utf-8") in reply.body:
            raise InstanceError("payload_invalid", "the instance repeats the token in an answer")
        return reply

    def _reserve(self) -> None:
        if self.usage is None:
            return
        while delay := self.usage.reserve():
            if delay > MAX_WAIT_SECONDS:
                raise InstanceError("rate_limited", "the instance asks for a longer pause")
            time.sleep(delay)


def _retried(method: str, error: InstanceError) -> bool:
    if error.code not in RETRIED:
        return False
    return error.code == REFUSED or method in REPEATABLE


def probe(instance: Instance, usage: Usage | None = None) -> Probe:
    """Read GET /api/, check that it is InvenTree, then read its OpenAPI schema."""
    with Connection(instance, usage) as connection:
        root = connection.get(API_PATH, authenticated=False)
        version, api_version = _identify(_json(root))
        openapi = connection.get(SCHEMA_PATH)
    return Probe(version, api_version, root, openapi)


def _identify(root: Any) -> tuple[str, str]:
    """The software and API versions of an InvenTree server."""
    if isinstance(root, dict) and root.get("server") == SERVER_NAME:
        version, api_version = root.get("version"), root.get("apiVersion")
        if isinstance(version, str) and version and type(api_version) is int:
            return version, str(api_version)
    raise InstanceError("payload_invalid", "the host does not answer as InvenTree")


def _json(reply: Reply) -> Any:
    try:
        return json.loads(reply.body)
    except (ValueError, RecursionError) as error:
        raise InstanceError("payload_invalid", "the host did not answer with JSON") from error


def _exchange(
    http: httpx.HTTPTransport,
    instance: Instance,
    method: str,
    url: str,
    extra: dict[str, str],
    content: bytes | None,
    accepted: frozenset[int],
) -> Reply:
    """One request. A refused one carries the pause that the answer asks for."""
    deadline = time.monotonic() + instance.timeout_seconds
    headers = {**HEADERS, **extra}
    if content is not None:
        headers["Content-Type"] = JSON_MEDIA
    request = httpx.Request(
        method,
        url,
        headers=headers,
        content=content,
        extensions={"timeout": httpx.Timeout(instance.timeout_seconds).as_dict()},
    )
    try:
        response = http.handle_request(request)
        try:
            if response.status_code not in accepted:
                pause = retry_after(response.headers.get("retry-after", "")) or 0.0
                told = response.status_code == BAD_REQUEST
                answer = _body(response, instance, deadline) if told else b""
                raise _refused(request, response.status_code, pause, answer)
            body = _body(response, instance, deadline)
        finally:
            response.close()
    except httpx.HTTPError as error:
        if tls_refused(error):
            hint = "the certificate is not valid for this host and CA"
            raise InstanceError("permission_denied", hint) from error
        raise InstanceError("transient_network", "the instance does not answer") from error
    return Reply(
        str(request.url),
        datetime.now(UTC),
        HttpExchange(
            method=request.method,
            status=response.status_code,
            request_headers=tuple(request.headers.multi_items()),
            response_headers=tuple(response.headers.multi_items()),
        ),
        body,
    )


def _refused(request: httpx.Request, status: int, pause: float, answer: bytes) -> InstanceError:
    """The declared code of a refused request. The hint names the call, never the answer."""
    hint = f"{request.method} {request.url.path} answered {status}"
    if status == LOCKED:
        return InstanceError("permission_denied", f"{hint}: the object is locked", pause, status)
    return InstanceError(response_failure(status).code, hint, pause, status, answer)


def _encode(value: object) -> str:
    if isinstance(value, Decimal):
        return format(value, "f")
    raise TypeError(type(value))


def _body(response: httpx.Response, instance: Instance, deadline: float) -> bytes:
    if response.headers.get("content-encoding", "identity").lower() != "identity":
        raise InstanceError("payload_invalid", "the instance ignored the identity encoding")
    body = bytearray()
    for chunk in response.iter_raw():
        body.extend(chunk)
        if len(body) > instance.max_response_bytes:
            raise InstanceError("budget_exhausted", "the response exceeds max_response_bytes")
        if time.monotonic() > deadline:
            raise InstanceError("transient_network", "the response exceeds timeout_seconds")
    return bytes(body)
