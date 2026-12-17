"""Fetch the API root and the OpenAPI schema of one InvenTree instance over verified HTTPS.

The root is read without the token. The token is sent only to a host that answers as InvenTree.
Every failure has one of the declared ingestion error codes.
"""

import json
import ssl
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import httpx

from kn.archive.model import HttpExchange
from kn.engine.http.network import tls_refused
from kn.engine.http.retry import response_failure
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


class InstanceError(RunFailure):
    """A declared error code, and what the operator can check."""

    def __init__(self, code: ErrorCode, hint: str) -> None:
        super().__init__(code)
        self.hint = hint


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


def probe(instance: Instance) -> Probe:
    """Read GET /api/, check that it is InvenTree, then read its OpenAPI schema."""
    try:
        token = read_token(instance.token_file)
    except (ClientError, OSError) as error:
        raise InstanceError("auth_failed", f"check the token file {instance.token_file}") from error
    try:
        trust = ssl.create_default_context(cafile=str(instance.ca_file))
    except OSError as error:
        raise InstanceError("permission_denied", f"check the CA {instance.ca_file}") from error
    # The transport follows no redirect, reads no proxy variable and logs no request.
    with httpx.HTTPTransport(verify=trust, trust_env=False) as http:
        root = _get(http, instance, API_PATH, {})
        version, api_version = _identify(_json(root))
        openapi = _get(http, instance, SCHEMA_PATH, {"Authorization": f"Token {token}"})
    if token.encode("utf-8") in openapi.body:
        raise InstanceError("payload_invalid", "the instance repeats the token in its schema")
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


def _get(http: httpx.HTTPTransport, instance: Instance, path: str, extra: dict[str, str]) -> Reply:
    deadline = time.monotonic() + instance.timeout_seconds
    request = httpx.Request(
        "GET",
        instance.url + path,
        headers={**HEADERS, **extra},
        extensions={"timeout": httpx.Timeout(instance.timeout_seconds).as_dict()},
    )
    try:
        response = http.handle_request(request)
        try:
            if response.status_code != httpx.codes.OK:
                failure = response_failure(response.status_code)
                raise InstanceError(failure.code, f"GET {path} answered {response.status_code}")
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
