"""Reviewed HTTP settings and exact-origin URL checks."""

from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

import httpx

from kn.archive.model import MAX_WARC_BODY, Limits
from kn.engine.outcomes import RunFailure

_MAX_URI = 8192


@dataclass(frozen=True, slots=True)
class HttpPolicy:
    allowed_hosts: frozenset[str]
    allow_redirects: bool
    auth_env: str | None
    secret_query_parameters: frozenset[str]
    max_requests: int
    timeout: int
    limits: Limits
    rate_requests: int
    rate_seconds: int
    etag: bool
    last_modified: bool
    content_types: frozenset[str]

    @classmethod
    def from_access(cls, access: dict[str, Any]) -> "HttpPolicy":
        budget = access["request_budget"]
        rate = access["rate_limit"]
        conditional = access["conditional_requests"]
        return cls(
            frozenset(access["allowed_hosts"]),
            access["redirect_policy"] == "allowlisted",
            access.get("auth_env"),
            frozenset(access.get("secret_query_parameters", ())),
            budget["max_requests"],
            budget["timeout_seconds"],
            Limits(
                min(budget["max_response_bytes"], MAX_WARC_BODY),
                min(budget["max_decoded_bytes"], MAX_WARC_BODY),
            ),
            rate["requests"],
            rate["per_seconds"],
            conditional["etag"],
            conditional["last_modified"],
            frozenset(access["content_types"]),
        )


@dataclass(frozen=True, slots=True)
class Validators:
    uri: str = field(repr=False)
    etag: str | None = field(default=None, repr=False)
    last_modified: str | None = field(default=None, repr=False)

    def headers(self, url: httpx.URL) -> dict[str, str]:
        if self.uri != str(url):
            return {}
        values = {}
        if self.etag:
            values["If-None-Match"] = self.etag
        if self.last_modified:
            values["If-Modified-Since"] = self.last_modified
        return values


def checked_url(policy: HttpPolicy, value: str, base: httpx.URL | None = None) -> httpx.URL:
    """Validate the raw reference before HTTPX normalizes the request URL."""
    if (
        not value
        or len(value) > _MAX_URI
        or any(not 33 <= ord(char) < 127 for char in value)
        or any(char in value for char in ("\\", "#"))
    ):
        raise RunFailure("permission_denied", "blocked")
    try:
        reference = urlsplit(value)
        if (
            (reference.scheme and not reference.netloc)
            or "@" in reference.netloc
            or "%" in reference.netloc
        ):
            raise ValueError
        target = httpx.URL(value) if base is None else base.join(value)
        authority = urlsplit(str(target))
        if (
            target.scheme != "https"
            or target.host not in policy.allowed_hosts
            or "@" in authority.netloc
            or "%" in authority.netloc
            or not 1 <= (target.port if target.port is not None else 443) <= 65535
            or len(str(target)) > _MAX_URI
        ):
            raise ValueError
    except (ValueError, httpx.InvalidURL):
        raise RunFailure("permission_denied", "blocked") from None
    return target


def origin(url: httpx.URL) -> httpx.URL:
    return url.copy_with(raw_path=b"/", query=None)
