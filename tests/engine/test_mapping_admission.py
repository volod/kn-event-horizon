"""Admission refuses mappings the engine cannot apply exactly, and contracts bind types."""

import pytest

from kn.contracts.model import Contract, Field, Table, canonical
from kn.engine.mapping.rules import compile_mapping
from kn.sources.config.schema import CrawlerConfigError
from tests.engine.mapping_fixtures import mapping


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


def _contract(field_id: str, logical: str, units: dict[str, str] | None = None) -> Contract:
    field = Field(
        name="value",
        field_id=field_id,
        logical_type=logical,
        required=False,
        primary_key=False,
        extensions_json=canonical({"units": units} if units else {}),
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
