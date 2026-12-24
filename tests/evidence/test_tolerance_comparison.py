"""Tolerance agreement compares the exact difference, whatever the active decimal context."""

from collections.abc import Iterator
from decimal import Decimal, localcontext

import pytest

from kn.evidence.candidates import agree
from tests.evidence.selection_fixtures import MAKER, MAKER_TWO, choose, kg, policy, stated

# Record 0133 D-3: at 28 digits the difference rounds to 10000000000 and agrees.
LONG = kg("10000000000.000000000000000001")
TINY = kg("0.000000000000000001")
TEN_BILLION = Decimal(10000000000)
PRECISIONS = (1, 6, 28, 60)


@pytest.fixture(params=PRECISIONS, ids=lambda prec: f"prec{prec}")
def context(request: pytest.FixtureRequest) -> Iterator[None]:
    with localcontext(prec=request.param):
        yield


@pytest.mark.usefixtures("context")
def test_agreement_is_exact_at_any_precision() -> None:
    pairs = [(LONG, kg("0"), TEN_BILLION), (kg("12"), kg("0"), Decimal(10))]
    for first, second, tolerance in pairs:
        assert not agree(first, second, tolerance)
        assert not agree(second, first, tolerance)


@pytest.mark.usefixtures("context")
def test_values_at_the_tolerance_agree() -> None:
    pairs = [
        (LONG, TINY, TEN_BILLION),
        (kg("10000000000"), kg("0"), TEN_BILLION),
        (kg("10"), kg("0"), Decimal(10)),
        (kg("-10"), kg("0"), Decimal("1E+1")),
        (kg("12.5"), kg("12.5"), Decimal(0)),
    ]
    for first, second, tolerance in pairs:
        assert agree(first, second, tolerance)
        assert agree(second, first, tolerance)
    assert not agree(kg("12.5"), kg("12.500000000000000001"), Decimal(0))


@pytest.mark.usefixtures("context")
def test_selection_does_not_depend_on_the_context() -> None:
    claims = [stated(MAKER, "12"), stated(MAKER_TWO, "0")]
    selection = choose(claims, policy(valueTolerance=10))
    assert selection is not None and selection.fact.unresolved_reason == "conflict"
    agreeing = [stated(MAKER, "10"), stated(MAKER_TWO, "0")]
    selection = choose(agreeing, policy(valueTolerance=10))
    assert selection is not None and selection.fact.verification_state == "corroborated"
