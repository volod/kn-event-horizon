"""Exact tolerance comparison: bounded work, and refusal where no context holds the tolerance."""

from collections.abc import Iterator
from decimal import Decimal, localcontext

import pytest

from kn.contracts.model import within_tolerance

PRECISIONS = (1, 6, 28, 60)
HUGE = Decimal("1E+999999999")


@pytest.fixture(params=PRECISIONS, ids=lambda prec: f"prec{prec}")
def context(request: pytest.FixtureRequest) -> Iterator[None]:
    with localcontext(prec=request.param):
        yield


@pytest.mark.usefixtures("context")
def test_hostile_exponents_compare_in_bounded_work() -> None:
    assert not within_tolerance(HUGE, Decimal("-1E-999999999"), HUGE)
    assert within_tolerance(HUGE, Decimal("1E-999999999"), HUGE)
    assert not within_tolerance(
        Decimal("9E+999999999999999999"), Decimal("-1E+999999999"), Decimal(1)
    )
    assert within_tolerance(Decimal(12), Decimal(0), HUGE)
    assert not within_tolerance(Decimal("1E-999999999999999999"), Decimal(0), Decimal(0))
    # A tolerance with more digits than the context holds is still compared exactly.
    tolerance = Decimal("1" * 100)
    assert within_tolerance(tolerance, Decimal(0), tolerance)
    assert not within_tolerance(Decimal("1" * 99 + "2"), Decimal(0), tolerance)
    # The largest exponent a decimal can hold is a tolerance like any other (review F-1).
    widest = Decimal("9E+999999999999999999")
    assert within_tolerance(widest, Decimal(0), widest)
    assert not within_tolerance(widest, Decimal("-1E+999999999999999999"), widest)


@pytest.mark.usefixtures("context")
def test_tolerances_outside_the_decimal_range_are_refused() -> None:
    with pytest.raises(ValueError, match="tolerance"):
        within_tolerance(
            Decimal(0), Decimal("1E-1000000000000000005"), Decimal("1E-1000000000000000005")
        )
    with pytest.raises(ValueError, match="tolerance"):
        within_tolerance(Decimal(0), Decimal(0), Decimal("Infinity"))
