"""One value gets one answer from the typed rows, the readers, the generated model and its schema."""

import json
import re
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime
from functools import cache
from typing import Any

import pytest
from jsonschema import Draft202012Validator, ValidationError
from jsonschema.validators import extend
from pydantic import TypeAdapter

from kn.archive.model import Moment
from kn.contracts.exports import artifacts
from kn.contracts.model import Field
from kn.contracts.registry import registered_contracts
from kn.engine.packages.cells import cell
from kn.evidence.values import DateValue
from kn.identity.tracking.mapping import stated_time
from kn.instants import read
from kn.interchange.values import instant_problems
from kn.partial_dates import is_partial_date
from kn.review.model import Instant
from kn.supply.contract import supply_contract
from kn.supply.rows import PartialDate
from tests.contracts.stored_values import (
    ACCEPTED_DATES,
    ACCEPTED_TIMES,
    ADMITTED,
    ASSERTIONS,
    FINER_TIMES,
    REFUSED_DATES,
    REFUSED_TIMES,
)
from tests.supply.fixtures import one_of_each

type Read = Callable[[str], object]
LIFECYCLE = "lifecycle_declarations"
DATE = Field("when", "test.when", "string", True, False, partial_date=True)
TIME = Field("at", "test.at", "timestamp", True, False)


def _ecma_pattern(
    validator: Any, pattern: str, instance: object, schema: Any
) -> Iterator[ValidationError]:
    """JSON Schema patterns are ECMA-262, where `$` never matches before a final line end."""
    del validator, schema
    if isinstance(instance, str) and not re.search(re.sub(r"\$$", r"\\Z", pattern), instance):
        yield ValidationError("the value does not match its pattern")


Wire = extend(Draft202012Validator, {"pattern": _ecma_pattern})


def _row(table: str) -> Any:
    return next(row for row in one_of_each() if table == row.TABLE)


def _wire(row: dict[str, Any]) -> dict[str, Any]:
    return json.loads(json.dumps(row, default=lambda value: value.isoformat()))


@cache
def _models() -> dict[str, Any]:
    namespace: dict[str, Any] = {}
    text = artifacts(supply_contract())["pydantic/models.py"]
    exec(compile(text, "models.py", "exec"), namespace)
    return namespace


@cache
def _schema(table: str) -> dict[str, Any]:
    return dict(json.loads(artifacts(supply_contract())[f"jsonschema/{table}.json"]))


def _generated(table: str, column: str) -> dict[str, Read]:
    """The generated layers of one column, each with the rest of a valid row."""
    row = _wire(_row(table).row())
    model = _models()["".join(part.capitalize() for part in table.split("_"))]
    return {
        "model": lambda value: getattr(
            model.model_validate_json(json.dumps({**row, column: value})), column
        ),
        "schema": lambda value: Wire(_schema(table)).validate({**row, column: value}),
    }


def _refused(layers: dict[str, Read], value: str) -> None:
    accepted = []
    for name, layer in layers.items():
        try:
            layer(value)
        except (ValueError, ValidationError):
            continue
        accepted.append(name)
    assert accepted == [], repr(value)


def _date_layers() -> dict[str, Read]:
    return {
        "claim": lambda value: DateValue(date=value).date,
        "row": TypeAdapter(PartialDate).validate_python,
        "cell": lambda value: cell(DATE, value),
        **_generated(LIFECYCLE, "effective_date"),
    }


@pytest.mark.parametrize("value", ACCEPTED_DATES)
def test_every_layer_keeps_a_date_of_the_calendar(value: str) -> None:
    for name, layer in _date_layers().items():
        assert layer(value) in {value, None}, name


@pytest.mark.parametrize("value", REFUSED_DATES)
def test_every_layer_refuses_a_date_that_the_calendar_does_not_have(value: str) -> None:
    _refused(_date_layers(), value)


def _in_calendar(text: str) -> bool:
    year, month, day = (*(int(part) for part in text.split("-")), 1, 1)[:3]
    try:
        date(year, month, day)
    except ValueError:
        return False
    return True


def test_the_date_rule_equals_the_calendar() -> None:
    years = [f"{year:04}" for year in range(10_000)]
    months = [f"{year}-{month:02}" for year in ("0000", "2026") for month in range(100)]
    days = [
        f"{year}-{month:02}-{day:02}"
        for year in ("0000", "0004", "1900", "2000", "2023", "2024", "9999")
        for month in range(14)
        for day in range(33)
    ]
    leaps = [f"{year}-02-29" for year in years]
    values = (*years, *months, *days, *leaps)
    assert [text for text in values if is_partial_date(text) != _in_calendar(text)] == []


@pytest.mark.parametrize("table", sorted(ADMITTED))
@pytest.mark.parametrize("value", ASSERTIONS)
def test_every_layer_admits_the_same_assertion_types(table: str, value: str) -> None:
    record = _row(table)
    layers: dict[str, Read] = {
        "row": lambda stated: type(record).model_validate(
            {**record.model_dump(), "assertion_type": stated}
        ),
        **_generated(table, "assertion_type"),
    }
    if value not in ADMITTED[table]:
        _refused(layers, value)
        return
    for layer in layers.values():
        layer(value)


def _time_layers() -> dict[str, Read]:
    def package(value: str) -> datetime:
        if instant_problems(value, ("fetched_at",)):
            raise ValueError("refused")
        return read(value)

    return {
        "row": TypeAdapter(Instant).validate_python,
        "cell": lambda value: cell(TIME, value),
        "package": package,
        **_generated(LIFECYCLE, "observed_at"),
    }


@pytest.mark.parametrize("value", ACCEPTED_TIMES)
def test_every_layer_reads_the_same_instant(value: str) -> None:
    for name, layer in _time_layers().items():
        found = layer(value)
        if name != "schema":
            assert isinstance(found, datetime)
            assert found.astimezone(UTC).isoformat() == ACCEPTED_TIMES[value], name


@pytest.mark.parametrize("value", REFUSED_TIMES)
def test_every_layer_refuses_a_time_that_it_cannot_keep(value: str) -> None:
    _refused(_time_layers(), value)


def test_every_partial_date_and_time_of_a_registered_contract_has_the_rule() -> None:
    """A contract cannot opt a column out, and no column needs a check of its own."""
    for contract in registered_contracts():
        compiled = artifacts(contract)
        checks = json.loads(compiled["postgresql/metadata.json"])["tables"]
        for table in contract.tables:
            properties = json.loads(compiled[f"jsonschema/{table.name}.json"])["properties"]
            for field in (item for item in table.fields if item.partial_date):
                pattern = _pattern(properties[field.name])
                assert _pattern(_schema(LIFECYCLE)["properties"]["effective_date"]) == pattern
                assert any(
                    field.name in check["expression"] and pattern in check["expression"]
                    for check in checks[table.name]["checks"]
                ), field.field_id


def _pattern(schema: dict[str, Any]) -> str:
    return str((schema.get("anyOf") or [schema])[0]["pattern"])


@pytest.mark.parametrize("value", FINER_TIMES)
def test_no_other_reader_drops_a_digit(value: str) -> None:
    """These readers accept more ISO 8601 forms, so they need the digit rule on their own."""
    _refused(
        {
            "source": lambda text: stated_time({}, text),
            "spaced": lambda text: stated_time({}, text.replace("T", " ")),
            "comma": lambda text: read(text.replace(".", ",")),
            "archive": lambda text: TypeAdapter(Moment).validate_json(json.dumps(text)),
        },
        value,
    )
