"""The request pace of plan and apply: the rate limit, the budget, `429` and `Retry-After`."""

from pathlib import Path

import pytest

from kn.interchange.inventree import session
from kn.interchange.inventree.export.errors import ExportError
from kn.interchange.inventree.export.pacing import Pacing, pacing
from kn.interchange.inventree.session import InstanceError
from tests.interchange.inventree.test_write_failures import COMPANIES, _apply, _company, site
from tests.interchange.inventree.write_site import WriteSite

__all__ = ["site"]


class Clock:
    """Time that passes only when the connection sleeps."""

    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    result = Clock()
    monkeypatch.setattr(session.time, "sleep", result.sleep)
    return result


def test_a_throttled_apply_waits_as_asked_and_completes(
    tmp_path: Path, site: WriteSite, clock: Clock
) -> None:
    site.fail("POST", COMPANIES, 429, headers={"Retry-After": "7"})
    site.fail("GET", "/api/metadata/company/", 429, headers={"Retry-After": "3"})
    result = _apply(tmp_path, _company(name="KN Throttled"), Pacing(100, 10, 1.0, clock))
    assert len(site.created(COMPANIES)) == 1
    assert {item.outcome for item in result.receipts} == {"read_back_equal"}
    assert sum(clock.slept) >= 10


def test_a_pause_longer_than_the_limit_ends_the_apply(
    tmp_path: Path, site: WriteSite, clock: Clock
) -> None:
    site.fail("POST", COMPANIES, 429, headers={"Retry-After": "3600"})
    with pytest.raises(ExportError) as stopped:
        _apply(tmp_path, _company(name="KN Long Pause"), Pacing(100, 10, 1.0, clock))
    assert stopped.value.reason == "rate_limited"
    assert site.created(COMPANIES) == []


def test_a_create_that_may_have_landed_is_never_sent_twice(
    tmp_path: Path, site: WriteSite, clock: Clock
) -> None:
    site.fail("POST", COMPANIES, 502, after=True)
    with pytest.raises(ExportError) as stopped:
        _apply(tmp_path, _company(name="KN Maybe"), Pacing(100, 10, 1.0, clock))
    assert stopped.value.reason == "transient_network"
    assert site.requests.count(("POST", COMPANIES)) == 1


def test_an_idempotent_call_is_retried_after_a_transient_failure(
    tmp_path: Path, site: WriteSite, clock: Clock
) -> None:
    site.fail("PATCH", COMPANIES, 503)
    result = _apply(tmp_path, _company(name="KN Retried"), Pacing(100, 10, 1.0, clock))
    assert {item.outcome for item in result.receipts} == {"read_back_equal"}
    assert clock.slept


def test_the_rate_limit_and_the_budget_hold(clock: Clock) -> None:
    pace = Pacing(3, 2, 1.0, clock)
    assert (pace.reserve(), pace.reserve()) == (0.0, 0.0)
    assert pace.reserve() == 1.0
    clock.now = 1.0
    assert pace.reserve() == 0.0
    pace.defer(5)
    assert pace.reserve() == 5.0
    clock.now = 6.0
    with pytest.raises(InstanceError) as spent:
        pace.reserve()
    assert spent.value.code == "budget_exhausted"


def test_the_pace_comes_from_the_instance_profile() -> None:
    config = {
        "access": {
            "request_budget": {"max_requests": 40},
            "rate_limit": {"requests": 2, "per_seconds": 1},
        }
    }
    pace = pacing(config)
    assert (pace.max_requests, pace.requests, pace.per_seconds) == (40, 2, 1.0)
    with pytest.raises(ExportError) as missing:
        pacing({"access": {}})
    assert missing.value.reason == "configuration"
