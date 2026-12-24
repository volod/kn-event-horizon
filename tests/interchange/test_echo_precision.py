"""Declared-scale echoes compare exact numbers, whatever the active decimal context."""

from collections.abc import Iterator
from decimal import localcontext

import pytest

from kn.interchange.sync.echo import echoes

PRECISIONS = (1, 6, 28, 60)
# Exceeds half a unit at scale 1 only past the 28th digit.
LONG_OVER = "12345678901234567890.05000000000000000001"
LONG_HALF = "12345678901234567890.05"
LONG_ROUNDED = "12345678901234567890.0"


@pytest.fixture(params=PRECISIONS, ids=lambda prec: f"prec{prec}")
def context(request: pytest.FixtureRequest) -> Iterator[None]:
    with localcontext(prec=request.param):
        yield


def _echo(last_write: object, counterpart: object, scale: int | None = 1) -> bool:
    return echoes(last_write, counterpart, value_kind="decimal", unit=None, scale=scale)


@pytest.mark.usefixtures("context")
def test_scale_echoes_are_exact_at_any_precision() -> None:
    assert not _echo("0.051", "0.0")
    assert not _echo(LONG_OVER, LONG_ROUNDED)
    assert _echo(LONG_HALF, LONG_ROUNDED)


@pytest.mark.usefixtures("context")
def test_scale_echoes_keep_the_half_unit_rule() -> None:
    assert _echo("0.05", "0.0")
    assert _echo("0.049", "0.0")
    assert _echo("0.051", "0.1")
    assert _echo(1.25, "1.2")
    assert not _echo("1.251", "1.2")
    # On the declared scale, though the context cannot hold its digits.
    assert _echo("1.23", "1.2")
    assert _echo("1.23", "1.20")
    assert _echo("120.04", "120")
    # Off the declared scale, or without one, a coarser number may be a person's edit.
    assert not _echo("1.2", "1.23")
    assert not _echo("1.23", "1.2", scale=None)
    assert not _echo("1.23", "1.2", scale=-1)


@pytest.mark.usefixtures("context")
def test_hostile_exponents_compare_in_bounded_work() -> None:
    assert not _echo("1E+999999999", "0")
    assert not _echo("1", "1E-999999999")
    assert _echo("1E-999999999", "0")
    assert _echo("-1E-999999999", "0")


@pytest.mark.usefixtures("context")
def test_large_declared_scales() -> None:
    scale = 2000000
    assert _echo("5E-2000001", "0", scale=scale)
    assert not _echo("6E-2000001", "0", scale=scale)
    assert _echo("1.000000000000000000000000000001", "1", scale=scale) is False
    # No context holds this half unit exactly, so the comparison is refused: no echo.
    assert not _echo("1E-1000000000000000005", "0", scale=10**18)
