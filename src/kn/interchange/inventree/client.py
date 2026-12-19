"""A small InvenTree REST client for the test stacks on this host.

It talks only to a loopback HTTPS URL, verifies the server with the stack's internal CA, and
reads the token from a private file. It never reaches an owner instance.
"""

import ipaddress
import ssl
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import Any, Self
from urllib.parse import urlsplit

import httpx

LOCALHOST = "localhost"
TIMEOUT_SECONDS = 30.0
# InvenTree list endpoints require a limit; offset pagination walks the rest.
PAGE_LIMIT = 100


class ClientError(RuntimeError):
    """The URL is not a loopback HTTPS URL, or the API refused a call."""


def loopback_url(url: str) -> str:
    """The URL without a trailing slash, when it is https:// on a loopback host."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    if parts.scheme != "https":
        raise ClientError(f"{url}: a test stack is reached over https:// only")
    try:
        # Names under localhost resolve to this host (RFC 6761).
        named = host == LOCALHOST or host.endswith(f".{LOCALHOST}")
        loopback = named or ipaddress.ip_address(host).is_loopback
    except ValueError:
        loopback = False
    if not loopback:
        raise ClientError(f"{url}: only a test stack on this host's loopback is allowed")
    return url.rstrip("/")


def read_token(path: Path) -> str:
    """The first line of a token file, which must not be readable by others."""
    if path.stat().st_mode & 0o077:
        raise ClientError(f"{path}: the token file must have mode 600")
    token = path.read_text(encoding="utf-8").splitlines()[0].strip() if path.stat().st_size else ""
    if not token:
        raise ClientError(f"{path}: the token file is empty")
    return token


@dataclass(frozen=True)
class Endpoint:
    """Where and how to reach one test stack."""

    url: str
    ca_file: Path
    token_file: Path


class Client:
    """List and create InvenTree objects through the REST API."""

    def __init__(self, endpoint: Endpoint) -> None:
        self._http = httpx.Client(
            base_url=loopback_url(endpoint.url),
            verify=ssl.create_default_context(cafile=str(endpoint.ca_file)),
            headers={"Authorization": f"Token {read_token(endpoint.token_file)}"},
            timeout=TIMEOUT_SECONDS,
            follow_redirects=False,
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self._http.close()

    def _call(self, method: str, path: str, **options: Any) -> Any:
        try:
            response = self._http.request(method, path, **options)
        except httpx.HTTPError as error:
            raise ClientError(f"{method} {path}: {error}") from error
        if response.is_error:
            raise ClientError(f"{method} {path}: HTTP {response.status_code} {response.text[:500]}")
        return response.json()

    def get(self, path: str, **filters: str | int) -> dict[str, Any]:
        """GET one object."""
        result: dict[str, Any] = self._call("GET", path, params=filters)
        return result

    def info(self) -> dict[str, Any]:
        """GET /api/: the server version and API version."""
        return self.get("/api/")

    def count(self, path: str, **filters: str | int) -> int:
        """The number of objects a list endpoint reports for the filters."""
        page = self._call("GET", path, params={**filters, "limit": 1, "offset": 0})
        return int(page["count"])

    def items(self, path: str, **filters: str | int) -> Iterator[dict[str, Any]]:
        """Every object of a list endpoint that matches the filters."""
        offset = 0
        while True:
            page = self._call(
                "GET", path, params={**filters, "limit": PAGE_LIMIT, "offset": offset}
            )
            yield from page["results"]
            offset += PAGE_LIMIT
            if offset >= int(page["count"]):
                return

    def create(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        """POST a new object and return it."""
        result: dict[str, Any] = self._call("POST", path, json=body)
        return result

    def update(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        """PATCH an object and return it."""
        result: dict[str, Any] = self._call("PATCH", path, json=body)
        return result
