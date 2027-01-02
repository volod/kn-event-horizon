"""Admission refuses mappings the engine cannot apply exactly, and contracts bind types."""

from dataclasses import replace
from typing import Any

import pytest

from kn.contracts.model import Contract, Field, Table, canonical
from kn.contracts.registry import registered_contracts
from kn.engine.mapping.model import InvalidRecord, MappedRecord, NativeRecord, Problem
from kn.engine.mapping.records import map_record
from kn.engine.mapping.rules import compile_mapping
from kn.sources.config.schema import CrawlerConfigError
from tests.engine.mapping_fixtures import context, mapping, native


@pytest.mark.parametrize(
    ("changes", "location"),
    [
        ({"fields": [{"native": "mass", "field_id": "x.mass", "unit": "furlong"}]}, "unit"),
        (
            {"fields": [{"native": "mass", "field_id": "x.mass", "revision_kind": "later"}]},
            "revision_kind",
        ),
        (
            {"fields": [{"native": "mass", "field_id": "x.mass", "unit": "g", "type": "text"}]},
            "type",
        ),
        ({"fields": [{"native": "status", "field_id": "x.status", "type": "text"}]}, "type"),
        (
            {"fields": [{"native": "a", "field_id": "x.a"}, {"native": "b", "field_id": "x.a"}]},
            "mapping",
        ),
        ({"fields": [], "relations": []}, "fields"),
        ({"codes": mapping()["codes"] * 2}, "codes"),
        (
            {"fields": [{"native": "name", "field_id": "x.name"}]},
            "codes",
        ),
        (
            {
                "identifiers": [
                    {"native": "id", "namespace": "x", "authority_level": "source_qualified"}
                ]
            },
            "authority_level",
        ),
        (
            {
                "identifiers": [
                    {"native": "id", "namespace": "x", "authority_level": "authoritative"}
                ]
            },
            "issuing_authority",
        ),
        (
            {
                "identity_attributes": [
                    {
                        "native": "code",
                        "field_id": "fixture.record.unmapped",
                        "normalizer": "casefold-v1",
                        "comparator": "exact",
                        "authority_level": "weak",
                    }
                ]
            },
            "identity_attributes",
        ),
        (
            {
                "time_fields": [
                    {"native": "a", "semantics": "valid_from"},
                    {"native": "b", "semantics": "effective_at"},
                ]
            },
            "semantics",
        ),
        (
            {
                "time_fields": [
                    {"native": "a", "semantics": "published_at", "timezone": "Mars/Base"}
                ]
            },
            "timezone",
        ),
    ],
)
def test_admission_refuses_mappings_the_engine_cannot_apply(
    changes: dict[str, object], location: str
) -> None:
    with pytest.raises(CrawlerConfigError) as error:
        compile_mapping(mapping(**changes), ())
    assert error.value.rule == "mappingRule"
    assert location in error.value.location


def _contract(
    field_id: str, logical: str, units: dict[str, str] | None = None, **traits: object
) -> Contract:
    field = Field(
        name="value",
        field_id=field_id,
        logical_type=logical,
        required=False,
        primary_key=False,
        extensions_json=canonical({"units": units} if units else traits),
    )
    table = Table(name="record", csv=False, fields=(field,))
    return Contract(
        contract_id="fixture.mapping",
        version="1.0.0",
        digest="a" * 64,
        schema="fixture",
        source_profile="fixture",
        tables=(table,),
    )


def test_contract_types_and_units_bind_the_mapping() -> None:
    mass = {
        "originalUnit": "g",
        "normalizedUnit": "kg",
        "quantityType": "mass",
        "conversionRule": "x",
    }
    compile_mapping(mapping(), (_contract("fixture.record.mass", "number", mass),))
    compile_mapping(mapping(), (_contract("fixture.record.launched", "date"),))
    for contract in (
        _contract("fixture.record.name", "number"),
        _contract("fixture.record.mass", "number", {**mass, "normalizedUnit": "t"}),
        _contract("fixture.record.count", "number", mass),
    ):
        with pytest.raises(CrawlerConfigError):
            compile_mapping(mapping(), (contract,))


ROLES = "classification.core.organization_roles.scheme"
ROLE_CODE = {
    "native": "roles",
    "code": "M",
    "concept": "core.organization_roles.manufacturer",
    "mapping_type": "exactMatch",
}


def test_a_classification_is_a_complete_list_of_concepts_of_its_scheme() -> None:
    def compiled(field: dict[str, Any], *codes: dict[str, Any]) -> None:
        base = mapping()
        stated = {"native": "roles", "field_id": ROLES, **field}
        given = {"fields": [*base["fields"], stated], "codes": [*base["codes"], *codes]}
        compile_mapping({**base, **given}, ())

    compiled({"cardinality": "many"}, ROLE_CODE)
    foreign = {**ROLE_CODE, "concept": "space.organization_roles.manufacturer"}
    column = {"cardinality": "many", "field_id": "semantic.entity_tags.concept_id"}
    for field, code, location in (
        ({}, ROLE_CODE, "type"),
        ({"cardinality": "many", "type": "text"}, None, "type"),
        ({"cardinality": "many"}, foreign, "field_id"),
        (column, ROLE_CODE, "field_id"),
    ):
        with pytest.raises(CrawlerConfigError, match=location):
            compiled(field, *([] if code is None else [code]))


KN_ID = {"role": "opaque_id", "kinds": ["object"]}


@pytest.mark.parametrize(
    ("mode", "many"), [("accumulate", True), ("priority", False), (None, False)]
)
def test_a_registered_field_decides_how_many_targets_a_relation_has(
    mode: str | None, many: bool
) -> None:
    traits = {"key": KN_ID, **({"updatePolicy": {"mode": mode}} if mode else {})}
    declared = (_contract("fixture.record.operated_by", "string", **traits),)
    rules = compile_mapping(mapping(), declared)
    row = native(operator=["op-1", "op-2"], revision_kind="scheduled")
    two = map_record(rules, context(), NativeRecord("/records/0", row, "uk", "satellite"))
    if not many:
        assert isinstance(two, InvalidRecord)
        assert two.problems == (Problem("value_invalid", "operator"),)
        row["operator"] = "op-1"
    found = map_record(rules, context(), NativeRecord("/records/0", row, "uk", "satellite"))
    assert isinstance(found, MappedRecord)
    (relation,) = found.relations
    assert relation.many is many
    # A relation has the times and the revision kind that the record states for its fields.
    (mass,) = (item for item in found.delivery.statements if item.field_id.endswith(".mass"))
    times = ("published", "valid_from", "valid_to", "revision_kind")
    assert {name: relation.stated.get(name) for name in times} == {
        name: getattr(mass, name) for name in times
    }


def test_a_source_states_no_key_of_kn_and_relates_only_kn_ids() -> None:
    for field, key in (("name", KN_ID), ("code", {"role": "content_key"})):
        with pytest.raises(CrawlerConfigError, match="field_id"):
            compile_mapping(mapping(), (_contract(f"fixture.record.{field}", "string", key=key),))
    with pytest.raises(CrawlerConfigError, match="relation_id"):
        compile_mapping(mapping(), (_contract("fixture.record.operated_by", "string"),))


@pytest.mark.parametrize(
    "traits",
    [
        {"temporalProfile": {"recordedTime": "value"}},
        {"temporalProfile": {"recordedTime": "x", "observedTime": "value"}},
        {"evidence": {"assertionField": "value", "referenceFields": []}},
        {"evidence": {"referenceFields": ["value"]}},
    ],
)
def test_a_source_states_no_column_that_kn_fills_from_the_claim(traits: dict[str, object]) -> None:
    contract = _contract("fixture.record.name", "string")
    table = replace(contract.tables[0], extensions_json=canonical(traits))
    with pytest.raises(CrawlerConfigError, match="field_id"):
        compile_mapping(mapping(), (replace(contract, tables=(table,)),))


@pytest.mark.parametrize(
    ("kind", "name", "field_id"),
    [
        ("fields", "field_id", "space.tariff_observation.source_id"),
        ("relations", "relation_id", "space.facility.kn_id"),
        ("relations", "relation_id", "space.service_constellation.kn_id"),
    ],
)
def test_a_source_states_neither_the_source_nor_the_object_of_a_row(
    kind: str, name: str, field_id: str
) -> None:
    block = {
        "record_key": ["id"],
        "fields": [{"native": "name", "field_id": "space.organization.legal_name"}],
        "classes": [{"native": "organization", "class_id": "core.ontology.Organization"}],
    }
    compile_mapping(block, registered_contracts())
    block[kind] = [{"native": "x", name: field_id}]
    with pytest.raises(CrawlerConfigError, match=name):
        compile_mapping(block, registered_contracts())
