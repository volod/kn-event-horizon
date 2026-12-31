"""End one HTTPS exchange early and check what the fetch keeps and what it reports."""

import asyncio
import logging
import socket
import time
from collections.abc import Callable
from contextlib import closing, nullcontext
from datetime import UTC, datetime, timedelta

import pytest

from kn.archive.model import Limits
from kn.engine.http import network
from kn.engine.http.policy import HttpPolicy
from kn.engine.http.session import Session
from kn.engine.outcomes import RunFailure
from kn.engine.sampling import SamplingDecision
from kn.sources.config.schema import CrawlerConfigError
from tests.engine.conftest import Reply, Site

JSON = {"Content-Type": "application/json"}
SECONDS = 1
PART = 80
LOGGER = "kn.engine.http"


class Usage:
    """Request accounting without a database. `after_read` runs where a run stores the bytes."""

    def __init__(self) -> None:
        self.requests = 0
        self.bytes = 0
        self.after_read: Callable[[], None] = lambda: None

    def reserve(self) -> float:
        self.requests += 1
        return 0.0

    def received(self, size: int) -> None:
        self.bytes += size
        self.after_read()

    def body_allowance(self, limit: int) -> nullcontext[None]:
        return nullcontext()

    def defer(self, seconds: float) -> None:
        return


@pytest.fixture
def usage() -> Usage:
    return Usage()


@pytest.fixture
def reports(caplog: pytest.LogCaptureFixture) -> Callable[[], list[str]]:
    """The messages of the fetch path, checked for anything that names the target."""
    caplog.set_level(logging.DEBUG)

    def read() -> list[str]:
        for private in ("localhost", "127.0.0.1", "/snapshot", "User-Agent", "application/json"):
            assert private not in caplog.text
        return [row.getMessage() for row in caplog.records if row.name.startswith(LOGGER)]

    return read


def _session(site: Site, usage: Usage, sampling: SamplingDecision | None = None) -> Session:
    policy = HttpPolicy(
        allowed_hosts=frozenset({"fixture.localhost"}),
        allow_redirects=True,
        auth_env=None,
        secret_query_parameters=frozenset(),
        max_requests=2,
        timeout=SECONDS,
        limits=Limits(4096, 4096),
        rate_requests=100,
        rate_seconds=1,
        etag=False,
        last_modified=False,
        content_types=frozenset({"application/json"}),
    )
    endpoint = f"https://fixture.localhost:{site.port}/snapshot"
    return Session(policy, endpoint, usage, None, None, sampling=sampling)


def _failure(site: Site, usage: Usage) -> RunFailure:
    with closing(_session(site, usage)) as session, pytest.raises(RunFailure) as failed:
        session.fetch()
    return failed.value


def _out_of_time() -> None:
    time.sleep(SECONDS + 0.1)


def test_a_reset_after_the_declared_body_keeps_the_page(
    site: Site, usage: Usage, reports: Callable[[], list[str]]
) -> None:
    site.routes["/snapshot"] = [Reply(body=site.body, headers=JSON, reset_after=len(site.body))]
    usage.after_read = site.await_reset
    with closing(_session(site, usage)) as session:
        assert session.fetch().body == site.body
    assert reports() == []


@pytest.mark.parametrize("declared", [True, False])
def test_a_reset_before_the_end_of_the_body_is_known_fails(
    site: Site, usage: Usage, reports: Callable[[], list[str]], declared: bool
) -> None:
    sent = PART if declared else len(site.body)
    site.routes["/snapshot"] = [
        Reply(body=site.body, headers=JSON, declared=declared, reset_after=sent)
    ]
    usage.after_read = site.await_reset
    assert _failure(site, usage).code == "transient_network"
    assert usage.bytes == sent
    assert reports() == ["the exchange failed: ReadError, caused by ConnectionResetError"]


def test_a_page_that_arrived_before_the_time_ended_is_kept(
    site: Site,
    usage: Usage,
    reports: Callable[[], list[str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The next fetch, which the end of the time stops in its name lookup, never repeats the page."""
    address_for = network.address_for

    async def looked_up(host: str, port: int, retry: int = 0) -> str:
        await asyncio.sleep(0)
        return await address_for(host, port, retry)

    monkeypatch.setattr(network, "address_for", looked_up)
    usage.after_read = _out_of_time
    with closing(_session(site, usage)) as session:
        assert session.fetch().body == site.body
        assert reports() == []
        with pytest.raises(RunFailure, match="transient_network"):
            session.fetch()
    assert site.requests == 1
    assert reports() == ["the exchange failed: TimeoutError"]


def test_the_end_of_the_time_inside_a_body_fails(
    site: Site, usage: Usage, reports: Callable[[], list[str]]
) -> None:
    def after_read() -> None:
        _out_of_time()
        site.bytes_read.set()

    site.routes["/snapshot"] = [Reply(body=site.body, headers=JSON, reset_after=PART)]
    usage.after_read = after_read
    assert _failure(site, usage).code == "transient_network"
    assert reports() == ["the exchange failed: TimeoutError"]


@pytest.mark.parametrize(
    ("path", "reply"),
    [
        ("/robots.txt", Reply(body=b"User-agent: *\n", headers={"Content-Type": "text/plain"})),
        ("/snapshot", Reply(302, headers={"Location": "/next", "Retry-After": "1"})),
    ],
)
def test_the_end_of_the_time_after_a_step_before_the_page_fails(
    site: Site, usage: Usage, monkeypatch: pytest.MonkeyPatch, path: str, reply: Reply
) -> None:
    """A complete robots file or redirect is not the page."""
    site.routes[path] = [reply]
    usage.after_read = _out_of_time
    monkeypatch.setattr(usage, "defer", lambda seconds: _out_of_time())
    assert _failure(site, usage).code == "transient_network"
    assert "/next" not in [hit for hit, _ in site.hits]


def test_a_sample_whose_approval_ended_is_refused_with_its_page(site: Site, usage: Usage) -> None:
    ends = datetime.now(UTC) + timedelta(seconds=SECONDS)
    decision = SamplingDecision("key", "scope", ends, 2, 4096)
    usage.after_read = _out_of_time
    with (
        closing(_session(site, usage, decision)) as session,
        pytest.raises(CrawlerConfigError) as refused,
    ):
        session.fetch()
    assert refused.value.rule == "samplingExpired"


def test_chunks_count_when_a_response_also_declares_a_length(site: Site, usage: Usage) -> None:
    half = len(site.body) // 2
    chunks = b"".join(
        b"%x\r\n%s\r\n" % (len(part), part) for part in (site.body[:half], site.body[half:], b"")
    )
    site.routes["/snapshot"] = [
        Reply(
            body=chunks,
            headers={**JSON, "Content-Length": str(half), "Transfer-Encoding": "chunked"},
        )
    ]
    with closing(_session(site, usage)) as session:
        assert session.fetch().body == site.body


def test_an_unknown_name_is_reported_by_the_class_of_its_error(
    site: Site,
    usage: Usage,
    reports: Callable[[], list[str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unknown(host: str, port: int, **kwargs: int) -> None:
        raise socket.gaierror(socket.EAI_NONAME, host)

    monkeypatch.undo()
    monkeypatch.setattr(socket, "getaddrinfo", unknown)
    assert _failure(site, usage).code == "transient_network"
    assert set(reports()) == {"the name was not resolved: gaierror"}
    assert usage.requests == 0
