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
from kn.interchange.export.model import ObjectSnapshot, Reading, Snapshot
from kn.interchange.export.observations import Statement, collect_observations
from kn.interchange.export.package import build_package
from kn.interchange.import_identity import load_profiles, record_source, waiting_record
from kn.interchange.import_load import plan_import
from kn.interchange.import_order import refuse_ties
from kn.interchange.import_read import open_package, seal_package
from kn.interchange.import_values import field_statement, field_version
from kn.interchange.schema import compile_schemas
from kn.interchange.validate import validate
from tests.interchange.builders import (
    OFFER,
    ORG,
    PART,
    attribute,
    emptied,
    examples,
    not_stated,
    stated,
)
from tests.interchange.test_interchange_key_independence import (
    _CLASSES,
    AS_OF,
    CONTRACT,
    EARLY,
    LATE,
    NOT_FOUND,
    RECORD,
    STOCK,
    _reading,
)
from tests.key_schemes import SCHEMES, keys_from
from tests.sample_keys import archive_id

A, B = {"warehouse": "a"}, {"warehouse": "b"}
STOCK_CLASS = "core.stock_observation"
OTHER_RECORD = SourceKey(source="fixture", key="other")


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
    """The fields of a package that import accepts, and the losses."""
    payload = build_package(
        snapshot, CONTRACT, Audience(), producer_instance_id="fixture", watermark=None
    )
    fields = [
        field for record in open_package(payload, CONTRACT).records for field in record["fields"]
    ]
    with ZipFile(io.BytesIO(payload)) as archive:
        return fields, json.loads(archive.read("loss-report.json"))["items"]


def _readings(statements: list[Statement]) -> list[tuple[object, object]]:
    """Conditions with a value or a missing reason, in the order of the conditions."""
    observations, _, omissions = collect_observations(statements, _CLASSES, CONTRACT)
    fields, losses = _exported(Snapshot(AS_OF, observations=observations, omissions=omissions))
    assert losses == []
    found = [
        (item.get("conditions"), item.get("value", item.get("missing_reason"))) for item in fields
    ]
    return sorted(found, key=lambda item: json.dumps(item[0]))


@pytest.mark.parametrize("scheme", SCHEMES)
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
        attribute(CONTRACT, class_id, "part.manufacturer", ORG),
        attribute(CONTRACT, class_id, "part.mpn", "LM358DR"),
    )
    part = ObjectSnapshot(PART, class_id, "active", attributes=key, readings=readings)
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
    assert _readings([held, other]) == [(A, "source_empty")]
    assert _readings([lost]) == [(A, "source_empty")]


def test_an_emptied_reading_names_the_record_of_its_value() -> None:
    value = record_source("p", _observation(stated(STOCK, "added", value=40, conditions=A)))
    empty = record_source("p", _observation(_field("emptied", conditions=A)))
    missing = record_source("p", _observation(_field("missing", conditions=A)))
    other = record_source("p", _observation(_field("emptied", conditions=B)))
    general = record_source("p", _observation(_field("emptied")))
    assert value == empty == missing
    assert len({value, other, general}) == 3
    statement = field_statement(_field("emptied", conditions=A), CONTRACT.fields_by_id[STOCK])
    assert statement is not None
    assert (statement.value, statement.conditions) == (None, A)


def test_a_field_version_changes_only_for_the_new_form() -> None:
    """A repeated import finds the version that an earlier import of the same claim journaled."""
    spec = CONTRACT.fields_by_id[STOCK]

    def version(field: dict[str, Any]) -> str:
        statement = field_statement(field, spec)
        assert statement is not None
        return field_version(statement, field["provenance"])

    plain, conditioned = _field("emptied"), _field("emptied", conditions=A)
    assert version(plain) != version(conditioned)
    assert version(_field("missing")) != version(_field("missing", conditions=A))
    assert version(stated(STOCK, "added", value=40)) == version(
        stated(STOCK, "added", value=40, conditions=A)
    )


def test_missing_reasons_of_two_condition_sets_are_no_conflict() -> None:
    first = _field("missing", conditions=A)
    second = {**_field("missing", conditions=B), "missing_reason": "not_applicable"}
    refuse_ties([_observation(first), _observation(second)], CONTRACT)
    with pytest.raises(InterchangeError) as refused:
        refuse_ties([_observation(first), _observation({**second, "conditions": A})], CONTRACT)
    assert refused.value.rule == "conflict"


@pytest.mark.parametrize("waits", [True, False])
def test_an_observation_field_that_is_empty_on_first_sight_waits(waits: bool) -> None:
    """The waiting statement has a record of its own, so an earlier value is still current."""
    record = _observation(
        stated("stock.kind", "added", value="on_hand", conditions=A),
        _field("emptied", conditions=A),
    )
    _, organization = examples(CONTRACT)["object-organization.json"]
    organization = {**organization, "fields": [emptied("organization.name")]}
    payload = seal_package([organization, record], CONTRACT, producer="p", as_of=AS_OF)
    planned = plan_import(
        open_package(payload, CONTRACT),
        CONTRACT,
        load_profiles(),
        package_producer="p",
        same_producer=True,
        record_id=archive_id("record"),
        fetch_id=archive_id("fetch"),
        inactive=frozenset(),
        known=lambda *_: False,
        waits=lambda *_: waits,
    )
    source = record_source("p", record)
    kind = SourceKey(source=source.source, key=f"{source.key}#stock.kind")
    quantity = SourceKey(source=source.source, key=f"{source.key}#{STOCK}")
    delivered = {row.delivery.record for _, rows in planned.others for row in rows}
    assert delivered == {kind} | ({waiting_record(quantity)} if waits else set())
    assert waiting_record(quantity) != quantity
    # The facts of an object already agree in both orders, so its empty field is an omission.
    assert planned.objects == ()
