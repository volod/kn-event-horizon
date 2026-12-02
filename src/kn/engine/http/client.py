"""Acquire one HTTP snapshot through reviewed access and crawler policy."""

import asyncio
import re
import ssl
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal, Protocol
from urllib.parse import unquote

import httpx

from kn.archive.model import HttpExchange
from kn.engine.http import network
from kn.engine.http.policy import HttpPolicy, Validators, checked_url, origin
from kn.engine.http.retry import REDIRECTS, TRANSIENT, backoff, response_failure, retry_after
from kn.engine.http.robots import AGENT, Robots
from kn.engine.outcomes import RunFailure
from kn.engine.sampling import SamplingDecision

_ROBOTS_LIMIT = 512_000
_MAX_REDIRECTS = 5
_BEARER = re.compile(r"[A-Za-z0-9._~+/=-]+")


class Usage(Protocol):
    def reserve(self) -> float: ...
    def received(self, size: int) -> None: ...
    def body_allowance(self, limit: int) -> AbstractContextManager[int | None]: ...
    def defer(self, seconds: float) -> None: ...


@dataclass(frozen=True, slots=True)
class Response:
    url: httpx.URL = field(repr=False)
    exchange: HttpExchange
    body: bytes = field(repr=False)
    location: str | None = field(default=None, repr=False)
    retry_delay: float = 0.0


class Fetcher:
    def __init__(
        self,
        policy: HttpPolicy,
        endpoint: str,
        usage: Usage,
        credential: str | None,
        validators: Validators | None,
    ) -> None:
        if policy.auth_env and (not credential or not _BEARER.fullmatch(credential)):
            raise RunFailure("auth_failed", "blocked")
        self.policy = policy
        self.endpoint = checked_url(policy, endpoint)
        self.usage = usage
        self.credential = credential
        self.validators = validators
        self.trust = ssl.create_default_context()
        self.robots: dict[httpx.URL, Robots] = {}
        self.requests = 0
        self.deadline = asyncio.get_running_loop().time() + policy.timeout

    async def snapshot(self) -> Response:
        url = self.endpoint
        for _ in range(_MAX_REDIRECTS + 1):
            self._check_credential_in_url(url)
            await self._check_robots(url)
            response = await self._request(url, robots=False)
            if response.exchange.status not in REDIRECTS:
                return response
            url = self._redirect(response)
        raise RunFailure("permission_denied", "blocked")

    async def _check_robots(self, url: httpx.URL) -> None:
        authority = origin(url)
        if authority not in self.robots:
            self.robots[authority] = await self._robots(authority.copy_with(path="/robots.txt"))
        if not self.robots[authority].allows(url.raw_path):
            raise RunFailure("permission_denied", "blocked")

    async def _robots(self, url: httpx.URL) -> Robots:
        for _ in range(_MAX_REDIRECTS + 1):
            self._check_credential_in_url(url)
            response = await self._request(url, robots=True)
            status = response.exchange.status
            if status in REDIRECTS:
                url = self._redirect(response)
                continue
            if status in {404, 410}:
                return Robots()
            if status != 200:
                raise response_failure(status)
            try:
                return _parse_robots(response)
            except UnicodeDecodeError:
                raise RunFailure("payload_invalid") from None
        raise RunFailure("permission_denied", "blocked")

    def _redirect(self, response: Response) -> httpx.URL:
        if not self.policy.allow_redirects or not response.location:
            raise RunFailure("permission_denied", "blocked")
        return checked_url(self.policy, response.location, response.url)

    def _check_credential_in_url(self, url: httpx.URL) -> None:
        if self.credential and self.credential in unquote(str(url)):
            raise RunFailure("permission_denied", "blocked")

    async def _request(self, url: httpx.URL, *, robots: bool) -> Response:
        delay = 0.0
        previous: Response | None = None
        for retry in range(self.policy.max_requests):
            try:
                response = await self._once(url, robots=robots, retry=retry)
            except RunFailure as error:
                if previous and error.code in {"budget_exhausted", "rate_limited"}:
                    return previous
                if error.code != "transient_network":
                    raise
                previous = None
                delay = backoff(retry)
            else:
                if response.exchange.status not in TRANSIENT | {429}:
                    return response
                previous, delay = response, response.retry_delay
            if not self._can_wait(delay):
                break
            await asyncio.sleep(delay)
        if previous is not None:
            return previous
        raise RunFailure("transient_network")

    async def _once(self, url: httpx.URL, *, robots: bool, retry: int) -> Response:
        address = await network.address_for(url.host, url.port or 443, retry)
        await self._reserve()
        headers = self._headers(url, robots=robots)
        limit = self.policy.limits.max_payload_bytes
        if robots:
            limit = min(limit, _ROBOTS_LIMIT)
        with self.usage.body_allowance(limit) as allowance:
            async with network.exchange(url, address, headers, trust=self.trust) as response:
                return await self._read_response(response, url, headers, retry, limit, allowance)

    async def _read_response(
        self,
        response: httpx.Response,
        url: httpx.URL,
        headers: dict[str, str],
        retry: int,
        limit: int,
        allowance: int | None,
    ) -> Response:
        status = response.status_code
        delay = self._retry_delay(status, response.headers, retry)
        if status == 304 and not headers.keys() & {"If-None-Match", "If-Modified-Since"}:
            raise RunFailure("payload_invalid")
        body = (
            await self._body(response, limit=limit, allowance=allowance) if status == 200 else b""
        )
        protocol: Literal["HTTP/1.0", "HTTP/1.1"] = (
            "HTTP/1.0" if response.http_version == "HTTP/1.0" else "HTTP/1.1"
        )
        exchange = HttpExchange(
            method="GET",
            status=status,
            request_headers=tuple(headers.items()),
            response_headers=tuple(response.headers.multi_items()),
            protocol=protocol,
        )
        return Response(url, exchange, body, response.headers.get("location"), delay)

    def _retry_delay(self, status: int, headers: httpx.Headers, retry: int) -> float:
        delay = backoff(retry) if status in TRANSIENT | {429} else 0.0
        if status in REDIRECTS | {429, 503}:
            minimum = retry_after(headers.get("retry-after", ""))
            if minimum is not None:
                delay = max(delay, minimum)
            if delay:
                self.usage.defer(delay)
        return delay

    def _headers(self, url: httpx.URL, *, robots: bool) -> dict[str, str]:
        headers = {
            "User-Agent": AGENT,
            "Accept": "text/plain" if robots else ", ".join(sorted(self.policy.content_types)),
            "Accept-Encoding": "identity" if robots else "gzip, deflate, identity",
        }
        if not robots:
            if self.credential and origin(url) == origin(self.endpoint):
                headers["Authorization"] = "Bearer " + self.credential
            if self.validators is not None:
                headers.update(self.validators.headers(url))
        return headers

    async def _reserve(self) -> None:
        while delay := self.usage.reserve():
            if not self.requests or not self._can_wait(delay):
                raise RunFailure("rate_limited", "blocked")
            await asyncio.sleep(delay)
        self.requests += 1
        if asyncio.get_running_loop().time() >= self.deadline:
            raise RunFailure("transient_network")

    def _can_wait(self, delay: float) -> bool:
        return (
            self.requests < self.policy.max_requests
            and asyncio.get_running_loop().time() + delay < self.deadline
        )

    async def _body(self, response: httpx.Response, *, limit: int, allowance: int | None) -> bytes:
        if allowance is not None:
            limit = allowance
        declared = response.headers.get("content-length", "").lstrip("0")
        if declared.isdecimal() and (len(declared) > len(str(limit)) or int(declared) > limit):
            raise RunFailure("budget_exhausted")
        body = bytearray()
        async for chunk in response.aiter_raw():
            size = len(chunk) if allowance is None else min(len(chunk), limit - len(body))
            if size:
                self.usage.received(size)
            if len(body) + len(chunk) > limit:
                raise RunFailure("budget_exhausted")
            body.extend(chunk)
        return bytes(body)


def _parse_robots(response: Response) -> Robots:
    headers = dict(response.exchange.response_headers)
    content_type = headers.get("content-type", "").partition(";")[0].strip().lower()
    if (
        content_type != "text/plain"
        or headers.get("content-encoding", "identity").lower() != "identity"
    ):
        raise RunFailure("payload_invalid")
    return Robots.parse(response.body.decode("utf-8-sig"))


async def fetch(
    policy: HttpPolicy,
    endpoint: str,
    usage: Usage,
    credential: str | None,
    validators: Validators | None,
    *,
    sampling: SamplingDecision | None = None,
) -> Response:
    fetcher = Fetcher(policy, endpoint, usage, credential, validators)
    if sampling is not None:
        sampling.check_expiry()
        remaining = (sampling.expires_at - datetime.now(UTC)).total_seconds()
        fetcher.deadline = min(fetcher.deadline, asyncio.get_running_loop().time() + remaining)
    try:
        async with asyncio.timeout_at(fetcher.deadline):
            return await fetcher.snapshot()
    except TimeoutError:
        if sampling is not None:
            sampling.check_expiry()
        raise RunFailure("transient_network") from None
