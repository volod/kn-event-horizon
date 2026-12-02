"""Verify URL, address, robots, and retry policy without network access."""

import asyncio
import socket
from datetime import UTC, datetime
from email.utils import format_datetime

import pytest

from kn.archive.model import Limits
from kn.engine.http.network import address_for, public_address
from kn.engine.http.policy import HttpPolicy, checked_url, origin
from kn.engine.http.retry import backoff, retry_after
from kn.engine.http.robots import Robots
from kn.engine.outcomes import RunFailure

POLICY = HttpPolicy(
    frozenset({"data.example.org", "mirror.example.org"}),
    True,
    None,
    frozenset(),
    8,
    5,
    Limits(1024, 1024),
    5,
    1,
    True,
    True,
    frozenset({"application/json"}),
)


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.0.0.7",
        "169.254.1.1",
        "100.64.0.1",
        "224.0.0.1",
        "::1",
        "::127.0.0.1",
        "::ffff:0:127.0.0.1",
        "fe80::1",
        "fd00::1",
        "fec0::1",
        "ff02::1",
        "::ffff:8.8.8.8",
        "64:ff9b::7f00:1",
        "2002:7f00:1::1",
    ],
)
def test_nonpublic_addresses_are_rejected(address: str) -> None:
    assert not public_address(address)


@pytest.mark.parametrize("address", ["8.8.8.8", "2606:4700::1111"])
def test_public_unicast_addresses_are_admitted(address: str) -> None:
    assert public_address(address)


def test_address_retries_can_use_another_verified_address(monkeypatch: pytest.MonkeyPatch) -> None:
    def addresses(host, port, **kwargs):
        return [
            (
                socket.AF_INET6,
                socket.SOCK_STREAM,
                socket.IPPROTO_TCP,
                "",
                ("2606:4700::1111", port, 0, 0),
            ),
            (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("8.8.8.8", port)),
        ]

    monkeypatch.setattr(socket, "getaddrinfo", addresses)
    assert asyncio.run(address_for("data.example.org", 443)) == "2606:4700::1111"
    assert asyncio.run(address_for("data.example.org", 443, retry=1)) == "8.8.8.8"


@pytest.mark.parametrize(
    "location",
    [
        "http://data.example.org/snapshot",
        "https://data.example.org./snapshot",
        "https://data.example.org:0/snapshot",
        "https://data.example.org:65536/snapshot",
        "https://data.example.org@mirror.example.org/snapshot",
        "https://@data.example.org/snapshot",
        "https://data.example.org.evil.invalid/snapshot",
        "//127.0.0.1/snapshot",
        "\\mirror.example.org",
        "/snapshot#fragment",
        "/bad\tpath",
        "",
    ],
)
def test_location_must_be_safe_before_url_normalization(location: str) -> None:
    source = checked_url(POLICY, "https://data.example.org/v1/snapshot")
    with pytest.raises(RunFailure, match="permission_denied"):
        checked_url(POLICY, location, source)


def test_relative_redirects_and_authorities() -> None:
    source = checked_url(POLICY, "https://data.example.org:444/v1/snapshot")
    redirected = checked_url(POLICY, "../next?view=full", source)
    assert str(redirected) == "https://data.example.org:444/next?view=full"
    assert str(origin(redirected)) == "https://data.example.org:444/"
    assert str(checked_url(POLICY, "//mirror.example.org/data", source)) == (
        "https://mirror.example.org/data"
    )


@pytest.mark.parametrize(
    ("path", "allowed"),
    [
        (b"/", True),
        (b"/private/path", False),
        (b"/private/public", True),
        (b"/private/public-more", False),
        (b"/pr%69vate/path", False),
        (b"/public?view=private", False),
        (b"/public?view=public", True),
        (b"/document.pdf", False),
        (b"/document.pdf?version=2", True),
        (b"/all", True),
    ],
)
def test_robots_uses_merged_agent_groups_and_most_specific_rule(path: bytes, allowed: bool) -> None:
    robots = Robots.parse(
        """User-Agent: *
Disallow: /all
User-agent: KNEventHorizon
Disallow: /private
Disallow: /public?view=private
Allow: /private/public$ # same size as the disallow below
Disallow: /private/public$
Sitemap: https://data.example.org/sitemap
User-agent: kneventhorizon
Disallow: /*.pdf$
"""
    )
    assert robots.allows(path) is allowed


def test_robots_falls_back_to_wildcard() -> None:
    assert not Robots.parse("User-Agent: *\nDisallow: /hidden").allows(b"/hidden")
    assert Robots.parse("User-Agent: *\nDisallow:").allows(b"/hidden")


def test_retry_delay_accepts_seconds_and_dates_without_integer_overflow() -> None:
    assert retry_after("002") == 2
    assert retry_after("9" * 5000) > 60
    assert retry_after(format_datetime(datetime(2000, 1, 1, tzinfo=UTC))) == 0
    assert retry_after(format_datetime(datetime(9998, 1, 1, tzinfo=UTC))) > 60
    assert retry_after("invalid") is None
    assert 0.25 <= backoff(0) <= 0.5
    assert 8 <= backoff(100) <= 16
