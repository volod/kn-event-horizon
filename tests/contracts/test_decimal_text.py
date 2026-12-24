"""Identifying decimals have one exact canonical text that never depends on a decimal context."""

import re
from collections.abc import Iterator
from decimal import Decimal, localcontext
from typing import Any

import pytest

from kn.contracts.model import DECIMAL_TEXT_DIGITS, Field, decimal_text
from kn.evidence.lineage import jsonable
from kn.evidence.values import NumberValue
from kn.identity.tracking.delivery import SetItem
from kn.interchange.export.model import Reading
from kn.interchange.export.render import field_document
from kn.interchange.load import load
from kn.quality.project_root import discover_project_root
from kn.review.model import KeyPart
from kn.review.targets import _key_part, content_version
from kn.supply.parameters import ConditionQuantity, ParameterObservation, conditions_json
from tests.evidence.selection_fixtures import policy
from tests.interchange.builders import provenance as interchange_provenance
from tests.supply.fixtures import PART, provenance

# Record 0124 F-8: both values normalize to 12345678901234567890.12345679 at 28 digits.
LOW = Decimal("12345678901234567890.123456789012345671")
HIGH = Decimal("12345678901234567890.123456789012345672")
PRECISIONS = (1, 6, 28, 60)
GRAMMAR = re.compile(r"-?(0|[1-9][0-9]*)(\.[0-9]*[1-9])?")
SOURCE = discover_project_root() / "src" / "kn"


@pytest.fixture(params=PRECISIONS, ids=lambda prec: f"prec{prec}")
def context(request: pytest.FixtureRequest) -> Iterator[None]:
    with localcontext(prec=request.param):
        yield


@pytest.mark.usefixtures("context")
def test_distinct_exact_decimals_keep_distinct_text() -> None:
    assert decimal_text(LOW) == "12345678901234567890.123456789012345671"
    assert decimal_text(HIGH) == "12345678901234567890.123456789012345672"


def _observation(value: Decimal) -> ParameterObservation:
    return ParameterObservation.model_validate(
        {
            **provenance().model_dump(),
            "subject_kn_id": PART,
            "field_id": "param.energy.active_current",
            "raw_value": "120 uA",
            "qualifier": "declared",
            "unit": "A",
            "value_typ": value,
            "normalized_unit": "A",
            "conversion_rule": "identity",
            "conditions": {"supply_voltage": ConditionQuantity(value=value, unit="V")},
        }
    )


def _rendered(value: object) -> Any:
    spec = load(discover_project_root()).fields_by_id["parameter.max"]
    reading = Reading(
        field_id=spec.field_id,
        change="changed",
        value=value,
        has_value=True,
        provenance=interchange_provenance(),
    )
    body, reason = field_document(reading, spec)
    assert reason is None and body is not None
    return body["value"]


def _number_key(value: Decimal) -> object:
    field = Field("amount", "test.amount", "number", required=True, primary_key=True)
    return _key_part(field, value).value


@pytest.mark.usefixtures("context")
def test_identifying_paths_keep_distinct_values() -> None:
    paths = {
        "conditions": lambda value: conditions_json(
            {"supply_voltage": ConditionQuantity(value=value, unit="V")}
        ),
        "record key": lambda value: _observation(value).key,
        "review version": lambda value: content_version({"field": value}),
        "review key": _number_key,
        "lineage": lambda value: jsonable({"value_number": value})["value_number"],
        "interchange": _rendered,
    }
    for name, path in paths.items():
        assert path(LOW) != path(HIGH), name
    assert _rendered(LOW) == decimal_text(LOW)
    assert jsonable({"value_number": HIGH}) == {"value_number": decimal_text(HIGH)}
    assert _number_key(LOW) == decimal_text(LOW)


@pytest.mark.parametrize(
    "values,text",
    [
        (("1.50", "1.5", "1.500", "15E-1"), "1.5"),
        (("100.000", "100", "1E+2", "0.1E3"), "100"),
        (("0", "-0", "0.000", "-0.00", "0E-18", "0E+5"), "0"),
        (("-2.50", "-2.5"), "-2.5"),
        (("0.000000000000000001", "1E-18"), "0.000000000000000001"),
        (("-0.0012",), "-0.0012"),
    ],
)
@pytest.mark.usefixtures("context")
def test_equal_decimals_share_one_text(values: tuple[str, ...], text: str) -> None:
    assert {decimal_text(Decimal(value)) for value in values} == {text}
    assert GRAMMAR.fullmatch(text)
    numbers = [Decimal(value) for value in values]
    assert len({content_version({"field": value}) for value in numbers}) == 1
    assert len({_number_key(value) for value in numbers}) == 1
    assert {jsonable({"n": value})["n"] for value in numbers} == {text}


@pytest.mark.usefixtures("context")
def test_review_keys_and_interchange_use_the_same_text() -> None:
    assert KeyPart(field_id="id", kind="number", value="100.000").value == "100"
    assert KeyPart(field_id="id", kind="number", value=str(LOW)).value == decimal_text(LOW)
    assert _rendered(Decimal("1.500")) == "1.5"
    assert _rendered(5) == "5"


@pytest.mark.parametrize("value", ["NaN", "sNaN", "Infinity", "-Infinity"])
def test_non_finite_decimals_are_refused(value: str) -> None:
    with pytest.raises(ValueError, match="finite"):
        decimal_text(Decimal(value))


@pytest.mark.usefixtures("context")
def test_storage_limits_stay_exact() -> None:
    largest = Decimal("99999999999999999999.999999999999999999")
    assert decimal_text(largest) == "99999999999999999999.999999999999999999"
    # Unary minus would round under the context; copy_negate only flips the sign.
    assert decimal_text(largest.copy_negate()) == "-99999999999999999999.999999999999999999"
    assert decimal_text(Decimal("1E+19")) == "10000000000000000000"


@pytest.mark.parametrize("value", ["1e999999999", "1e-999999999", "1e99999999999999999"])
def test_hostile_exponents_are_refused_before_writing_digits(value: str) -> None:
    with pytest.raises(ValueError, match=f"at most {DECIMAL_TEXT_DIGITS} digits"):
        decimal_text(Decimal(value))


def test_the_digit_bound_counts_written_digits() -> None:
    assert len(decimal_text(Decimal("1E+999"))) == DECIMAL_TEXT_DIGITS
    # The text also holds the decimal point.
    assert len(decimal_text(Decimal("1E-999"))) == DECIMAL_TEXT_DIGITS + 1
    for refused in ("1E+1000", "1E-1000", "1." + "1" * DECIMAL_TEXT_DIGITS):
        with pytest.raises(ValueError):
            decimal_text(Decimal(refused))


@pytest.mark.usefixtures("context")
def test_json_dumps_of_identifying_values_use_the_decimal_text() -> None:
    dumped = {
        value: NumberValue(number=Decimal(value)).model_dump(mode="json")["number"]
        for value in ("0", "-0", "0.0000001", "1.20")
    }
    assert dumped == {"0": "0", "-0": "0", "0.0000001": "0.0000001", "1.20": "1.2"}
    assert NumberValue.model_validate_json(NumberValue(number=LOW).model_dump_json()).number == LOW
    items = {
        SetItem(value=NumberValue(number=Decimal(value)), locator="/x").item_key
        for value in ("0", "-0", "0E+3")
    }
    assert len(items) == 1
    assert policy(valueTolerance="0").digest == policy(valueTolerance="0.0").digest
    assert policy(valueTolerance="0.5").model_dump(mode="json")["value_tolerance"] == "0.5"


def test_no_source_rounds_through_normalize() -> None:
    found = [
        f"{path.relative_to(SOURCE)}:{number}"
        for path in sorted(SOURCE.rglob("*.py"))
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if ".normalize()" in line
    ]
    assert found == []
