"""A field without a value keeps the conditions that tell its reading apart."""

import io
import json
from typing import Any
from zipfile import ZipFile

import pytest
from jsonschema import Draft202012Validator

from kn.evidence.ranking import Audience
from kn.evidence.values import Missing
from kn.identity.model import SourceKey
from kn.interchange.errors import InterchangeError
from kn.interchange.export.declarations import OTHER_READING
from kn.interchange.export.model import ExportLoss, ObjectSnapshot, Reading, Snapshot, Statement
from kn.interchange.export.observations import collect_observations
from kn.interchange.export.package import build_package
from kn.interchange.field_values import field_statement
from kn.interchange.package_records import record_key
from kn.interchange.package_ties import refuse_ties
from kn.interchange.schema import compile_schemas
from kn.interchange.validate import validate
from tests.every_case import every_case
from tests.interchange.builders import (
    OFFER,
    ORG,
    PART,
    attribute,
    emptied,
    evident,
    held,
    not_stated,
    stated,
)
from tests.interchange.sealing import read_records
from tests.interchange.test_interchange_key_independence import (
    _CLASSES,
    AS_OF,
    CONTRACT,
    EARLY,
    LATE,
    NOT_FOUND,
    OBJECTS,
    RECORD,
    STOCK,
    _reading,
)
from tests.key_schemes import SCHEMES, keys_from

A, B = {"warehouse": "a"}, {"warehouse": "b"}
STOCK_CLASS = "core.stock_observation"
OTHER_RECORD = SourceKey(source="fixture", key="other")
OTHER_SOURCE = SourceKey(source="counterpart", key="other")


def _observation(*fields: dict[str, Any]) -> dict[str, Any]:
    return {
        "class": STOCK_CLASS,
        "contract_version": "0.1.0",
        "fields": list(fields),
        "subject_class": "core.supplier_offer",
        "subject_kn_id": OFFER,
    }


def _field(kind: str, **extra: Any) -> dict[str, Any]:
    if kind == "emptied":
        return {**emptied(STOCK), **extra}
    if kind == "missing":
        return stated(STOCK, "added", missing_reason="not_found", **extra)
    return {**not_stated(STOCK), **extra}


@pytest.mark.parametrize(
    ("kind", "name", "value", "accepted"),
    [
        ("emptied", "conditions", A, True),
        ("missing", "conditions", A, True),
        ("not_stated", "conditions", A, False),
        ("emptied", "unit", "m", False),
        ("missing", "unit", "m", False),
        ("emptied", "qualifier", "declared", False),
        ("missing", "qualifier", "declared", False),
    ],
)
def test_a_field_without_a_value_carries_conditions_and_no_other_context(
    kind: str, name: str, value: object, accepted: bool
) -> None:
    document = _observation(_field(kind, **{name: value}))
    if accepted:
        validate(document, "observation_record", CONTRACT)
    else:
        with pytest.raises(InterchangeError):
            validate(document, "observation_record", CONTRACT)
    # The published schema and the semantic checks agree where the schema states the rule.
    if kind != "missing":
        schema = compile_schemas(CONTRACT)["observation_record"]
        assert Draft202012Validator(schema).is_valid(document) is accepted


def _statement(
    name: str,
    value: object,
    conditions: dict[str, Any],
    *,
    at: str = LATE,
    record: SourceKey = RECORD,
) -> Statement:
    reading = _reading(name, STOCK, value, at)
    return Statement(OFFER, STOCK_CLASS, STOCK, conditions, reading, record)


def _exported(snapshot: Snapshot) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The fields of a package that verification accepts, and the losses."""
    payload = build_package(snapshot, CONTRACT, Audience(), producer_instance_id="fixture")
    fields = [field for record in read_records(payload, CONTRACT) for field in record["fields"]]
    with ZipFile(io.BytesIO(payload)) as archive:
        return fields, json.loads(archive.read("loss-report.json"))["items"]


def _readings(statements: list[Statement], others: int = 0) -> list[tuple[object, object]]:
    """Conditions with a value or a missing reason, in the order of the conditions.

    The loss report names only the values of `others`, the records that do not stand.
    """
    observations, _, omissions = collect_observations(statements, _CLASSES, CONTRACT)
    fields, losses = _exported(
        Snapshot(AS_OF, OBJECTS, observations=observations, omissions=omissions)
    )
    assert omissions == (ExportLoss(OTHER_READING, STOCK_CLASS, OFFER, STOCK),) * others
    assert sum(item["count"] for item in losses) == others
    found = [
        (item.get("conditions"), item.get("value", item.get("missing_reason"))) for item in fields
    ]
    return sorted(found, key=lambda item: json.dumps(item[0]))


@every_case("scheme", SCHEMES)
def test_each_reading_is_exported_under_its_own_conditions(scheme: str) -> None:
    with keys_from(scheme):
        assert _readings(
            [
                _statement("a", None, A),
                _statement("b", 40, B),
                _statement("c", NOT_FOUND, {"warehouse": "c"}),
                _statement("general", None, {}),
            ]
        ) == [
            (None, "source_empty"),
            (A, "source_empty"),
            (B, 40),
            ({"warehouse": "c"}, "not_found"),
        ]


def test_conditions_that_the_wire_cannot_carry_name_an_emptied_reading_by_their_series() -> None:
    dotted = {"price.quantity": "1"}
    ((full, _),) = _readings([_statement("a", 40, dotted)])
    ((empty, reason),) = _readings([_statement("a", None, dotted)])
    assert reason == "source_empty"
    assert isinstance(empty, dict) and set(empty) == {"series"}
    assert empty == full


def test_an_object_field_without_a_value_keeps_its_conditions() -> None:
    readings: tuple[Reading, ...] = (
        _reading("a", "physical.weight", Missing(reason="not_disclosed"), LATE, conditions=A),
        _reading("b", "physical.length", None, LATE, conditions=B),
    )
    class_id = "core.manufacturer_part"
    key = (
        evident(attribute(CONTRACT, class_id, "part.manufacturer", ORG)),
        evident(attribute(CONTRACT, class_id, "part.mpn", "LM358DR")),
    )
    part = ObjectSnapshot(
        PART, class_id, "active", attributes=key, readings=readings, classes=(held(class_id),)
    )
    fields, losses = _exported(Snapshot(AS_OF, objects=(part,)))
    assert losses == []
    assert {item["field_id"]: item["conditions"] for item in fields} == {
        "physical.weight": A,
        "physical.length": B,
    }


def test_a_set_that_lost_one_member_is_not_an_emptied_reading() -> None:
    lost = _statement("lost", None, A)
    held = _statement("held", 40, A, at=EARLY)
    assert _readings([held, lost]) == [(A, 40)]
    # Another record that states the field empty later is a later statement of the same reading.
    other = _statement("lost", None, A, record=OTHER_RECORD)
    assert _readings([held, other], others=1) == [(A, "source_empty")]
    assert _readings([lost]) == [(A, "source_empty")]


def test_a_source_empties_only_what_it_stated_itself() -> None:
    """A counterpart that takes its value back leaves the older one of another source."""
    held = _statement("held", 40, A, at=EARLY)
    ended = _statement("ended", None, A, record=OTHER_SOURCE)
    assert _readings([held, ended]) == [(A, 40)]
    assert _readings([ended]) == [(A, "source_empty")]
    # An earlier value of the source that emptied the field does not return either.
    other = SourceKey(source=OTHER_SOURCE.source, key="earlier")
    earlier = _statement("earlier", 50, A, at=EARLY, record=other)
    assert _readings([held, earlier, ended], others=1) == [(A, 40)]


def test_an_emptied_reading_names_the_record_of_its_value() -> None:
    value = record_key("p", _observation(stated(STOCK, "added", value=40, conditions=A)))
    empty = record_key("p", _observation(_field("emptied", conditions=A)))
    missing = record_key("p", _observation(_field("missing", conditions=A)))
    other = record_key("p", _observation(_field("emptied", conditions=B)))
    general = record_key("p", _observation(_field("emptied")))
    assert value == empty == missing
    assert len({value, other, general}) == 3
    statement = field_statement(_field("emptied", conditions=A), CONTRACT.fields_by_id[STOCK])
    assert statement is not None
    assert (statement.value, statement.conditions) == (None, A)


def test_missing_reasons_of_two_condition_sets_are_no_conflict() -> None:
    first = _field("missing", conditions=A)
    second = {**_field("missing", conditions=B), "missing_reason": "not_applicable"}
    refuse_ties([_observation(first), _observation(second)], CONTRACT)
    with pytest.raises(InterchangeError) as refused:
        refuse_ties([_observation(first), _observation({**second, "conditions": A})], CONTRACT)
    assert refused.value.rule == "conflict"
