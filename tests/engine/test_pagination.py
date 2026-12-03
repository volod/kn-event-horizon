"""Next-page requests derive from the previous page and never leave the endpoint origin."""

import json

import pytest

from kn.engine.http.pagination import Pagination
from kn.engine.http.policy import HttpPolicy
from kn.engine.outcomes import RunFailure

ENDPOINT = "https://data.example.org/v1/records?kind=all"
POLICY = HttpPolicy.from_access(
    {
        "allowed_hosts": ["data.example.org", "mirror.example.org"],
        "redirect_policy": "deny",
        "request_budget": {
            "max_requests": 5,
            "timeout_seconds": 5,
            "max_response_bytes": 1024,
            "max_decoded_bytes": 1024,
        },
        "rate_limit": {"requests": 1, "per_seconds": 1},
        "conditional_requests": {"etag": False, "last_modified": False},
        "content_types": ["application/json"],
    }
)


def page(**members: object) -> bytes:
    return json.dumps({"records": [], **members}).encode()


def paging(**declared: object) -> Pagination:
    pagination = Pagination.from_access({"pagination": declared})
    assert pagination is not None
    return pagination


def test_next_links_resolve_against_the_page_and_keep_the_origin() -> None:
    links = paging(strategy="next_link", response_field="links.next")
    body = page(links={"next": "/v1/records?after=b"})
    following = links.next(POLICY, ENDPOINT, ENDPOINT, 1, body, len)
    assert following == "https://data.example.org/v1/records?after=b"
    assert links.next(POLICY, ENDPOINT, ENDPOINT, 1, page(links={"next": None}), len) is None
    assert links.next(POLICY, ENDPOINT, ENDPOINT, 1, page(), len) is None
    for target in ("https://mirror.example.org/v1/records", "http://data.example.org/v1"):
        with pytest.raises(RunFailure) as refused:
            links.next(POLICY, ENDPOINT, ENDPOINT, 1, page(links={"next": target}), len)
        assert refused.value.code == "permission_denied"
    with pytest.raises(RunFailure, match="payload_invalid"):
        links.next(POLICY, ENDPOINT, ENDPOINT, 1, b"{", len)
    with pytest.raises(RunFailure, match="payload_invalid"):
        links.next(POLICY, ENDPOINT, ENDPOINT, 1, page(links={"next": ["x"]}), len)


def test_cursors_page_numbers_and_offsets() -> None:
    cursor = paging(strategy="cursor", response_field="cursor", parameter="after")
    assert cursor.first(ENDPOINT) == ENDPOINT
    following = cursor.next(POLICY, ENDPOINT, ENDPOINT, 1, page(cursor=17), len)
    assert following == "https://data.example.org/v1/records?kind=all&after=17"
    numbered = paging(strategy="page", parameter="page", page_size_parameter="limit", page_size=2)
    first = numbered.first(ENDPOINT)
    assert first == "https://data.example.org/v1/records?kind=all&limit=2&page=1"
    assert numbered.next(POLICY, ENDPOINT, first, 1, b"", lambda _: 2) == (
        "https://data.example.org/v1/records?kind=all&limit=2&page=2"
    )
    assert numbered.next(POLICY, ENDPOINT, first, 1, b"", lambda _: 1) is None
    offset = paging(strategy="offset", parameter="offset", page_size_parameter="limit", page_size=2)
    start = offset.first(ENDPOINT)
    assert start.endswith("limit=2&offset=0")
    assert offset.next(POLICY, ENDPOINT, start, 2, b"", lambda _: 2).endswith("offset=4")
    assert offset.next(POLICY, ENDPOINT, start, 3, b"", lambda _: 0) is None


def test_an_unpaginated_profile_declares_no_pagination() -> None:
    assert Pagination.from_access({}) is None
