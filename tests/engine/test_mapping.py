"""Configuration maps native records to typed claims without source-specific code."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from kn.contracts.physical import extensions
from kn.contracts.registry import registered_contracts
from kn.engine.mapping.model import InvalidRecord, MappedRecord, NativeRecord, Problem
from kn.engine.mapping.records import map_record
from kn.engine.mapping.units import UNITS, unit
from kn.engine.mapping.values import CODE_LANGUAGE
from kn.evidence.records import Time
from kn.evidence.values import (
    BooleanValue,
    ConceptValue,
    DateValue,
    NumberValue,
    TextValue,
)
from kn.identity.matching.observe import Key, Reading
from kn.identity.model import SourceKey
from kn.identity.tracking.delivery import Statement
from tests.contracts.test_lint import EXAMPLES
from tests.engine.mapping_fixtures import FETCHED, SOURCE, context, mapping, native, rules


def mapped(**changes: object) -> MappedRecord:
    result = map_record(
        rules(), context(), NativeRecord("/records/0", native(**changes), "uk", "satellite")
    )
    assert isinstance(result, MappedRecord), result
    return result


def problems(row: NativeRecord, **changes: object) -> tuple[Problem, ...]:
    result = map_record(rules(**changes), context(), row)
    assert isinstance(result, InvalidRecord), result
    return result.problems


def values(record: MappedRecord) -> dict[str, object]:
    return {item.field_id: item.value for item in record.delivery.statements}


def mass_statement(record: MappedRecord) -> Statement:
    return next(
        item for item in record.delivery.statements if item.field_id == "fixture.record.mass"
    )


def test_fields_map_to_typed_values_with_logged_units() -> None:
    record = mapped()
    stated = values(record)
    assert stated["fixture.record.name"] == TextValue(text="Sich-2", language="uk")
    assert stated["fixture.record.mass"] == NumberValue(
        number=Decimal("176.5"), normalized_unit="kg", conversion_rule="g-to-kg"
    )
    mass = mass_statement(record)
    assert (mass.original_value, mass.original_unit) == ("176500", "g")
    assert stated["fixture.record.count"] == NumberValue(number=Decimal(4))
    assert stated["fixture.record.active"] == BooleanValue(boolean=True)
    assert stated["fixture.record.launched"] == DateValue(date="2011-08")
    assert stated["fixture.record.status"] == ConceptValue(concept="fixture.status.active")


def test_lists_relations_classes_and_identity_inputs_map_by_configuration() -> None:
    record = mapped()
    (documents,) = record.delivery.sets
    assert [item.value for item in documents.items] == [
        TextValue(text="a.pdf", language="uk"),
        TextValue(text="b.pdf", language="uk"),
    ]
    assert [item.locator for item in documents.items] == [
        "/records/0/documents/0",
        "/records/0/documents/1",
    ]
    assert record.entity_class == "fixture.record"
    assert record.relations[0].targets == (
        (SourceKey(source=SOURCE, key="op-1"), "/records/0/operator/0"),
    )
    assert record.observation.authoritative == (
        Key(namespace="cospar", issuer="COSPAR", value="2011-044A"),
    )
    assert record.observation.attributes == (
        Reading(field_id="fixture.record.code", value="SICH2"),
    )


def test_versions_and_declared_times_reach_the_delivery() -> None:
    record = mapped()
    delivery, mass = record.delivery, mass_statement(record)
    assert (delivery.version, delivery.ordering) == ("3", "version")
    assert delivery.source_updated_at == datetime(2026, 4, 30, 10, tzinfo=UTC)
    assert mass.published == Time(at=datetime(2026, 4, 29, 5, 15, tzinfo=UTC), precision="minute")
    assert mass.valid_from == Time(at=datetime(2011, 8, 16, 21, tzinfo=UTC), precision="day")
    assert mass.valid_to == Time(at=datetime(2030, 1, 1, tzinfo=UTC), precision="day")
    assert delivery.fetched_at == FETCHED and mass.locator == "/records/0/mass"


def test_a_native_key_too_long_for_a_kn_key_quarantines_its_record() -> None:
    long = "x" * 66_000
    row = NativeRecord("/records/0", native(id=long), "uk", "satellite")
    assert problems(row) == (Problem("value_invalid", "id"),)
    row = NativeRecord("/records/0", native(operator=long), "uk", "satellite")
    assert problems(row) == (Problem("value_invalid", "operator"),)


def test_unmapped_codes_stay_strings_and_unknown_numbers_never_become_zero() -> None:
    stated = values(mapped(status="007", mass=None, count=" "))
    assert stated["fixture.record.status"] == TextValue(text="007", language=CODE_LANGUAGE)
    assert stated["fixture.record.mass"] is None and stated["fixture.record.count"] is None
    for value in ("unknown", "NaN", "Infinity", True, [1], "1,5"):
        row = NativeRecord("/records/0", native(mass=value), "uk", "satellite")
        assert problems(row) == (Problem("value_invalid", "mass"),)


def test_omitted_fields_are_not_stated_and_empty_lists_clear_sets() -> None:
    row = native(documents=[])
    del row["name"]
    record = map_record(rules(), context(), NativeRecord("/records/0", row, "uk", "satellite"))
    assert isinstance(record, MappedRecord)
    assert "fixture.record.name" not in values(record)
    assert record.delivery.sets[0].items == ()


def test_record_problems_are_collected_without_values() -> None:
    row = NativeRecord(
        "/records/0",
        native(id=" ", updated="yesterday", active="maybe", launched="2011-8-1"),
        "uk",
        "rocket",
    )
    assert set(problems(row)) == {
        Problem("record_key_missing", "id"),
        Problem("class_unmapped"),
        Problem("time_invalid", "updated"),
        Problem("value_invalid", "active"),
        Problem("value_invalid", "launched"),
    }
    naive = NativeRecord("/records/0", native(published="2026-04-29T08:15:00"), "uk", "satellite")
    assert problems(naive) == (Problem("time_invalid", "published"),)
    backwards = NativeRecord("/records/0", native(until="01.01.2000"), "uk", "satellite")
    assert problems(backwards) == (Problem("time_invalid"),)


def test_partial_dates_keep_their_precision() -> None:
    record = mapped(**{"from": "2011"})
    first = record.delivery.statements[0]
    assert first.valid_from == Time(at=datetime(2010, 12, 31, 22, tzinfo=UTC), precision="year")
    record = mapped(published="2026-04-29T08:15:00.25+00:00")
    assert record.delivery.statements[0].published == Time(
        at=datetime(2026, 4, 29, 8, 15, 0, 250000, tzinfo=UTC), precision="subsecond"
    )


def test_a_timestamp_is_one_text_for_one_instant() -> None:
    fields = [{"native": "seen", "field_id": "fixture.record.seen", "type": "timestamp"}]
    changes = {"fields": fields, "codes": [], "identity_attributes": []}
    for text in ("2026-01-15T14:00:00+02:00", "2026-01-15T12:00:00Z"):
        row = NativeRecord("/records/0", native(seen=text), "uk", "satellite")
        record = map_record(rules(**changes), context(), row)
        assert isinstance(record, MappedRecord)
        assert values(record) == {
            "fixture.record.seen": TextValue(text="2026-01-15T12:00:00+00:00", language="zxx")
        }
    for text in ("2026-01-15T14:00:00", "2026-01-15", "soon"):
        row = NativeRecord("/records/0", native(seen=text), "uk", "satellite")
        assert problems(row, **changes) == (Problem("value_invalid", "seen"),)


def test_units_convert_exactly_and_refuse_rounding() -> None:
    assert unit("lb").convert(Decimal(2)).number == Decimal("0.90718474")
    assert unit("degC").convert(Decimal("-273.15")).number == Decimal(0)
    assert unit("kg").convert(Decimal(5)).conversion_rule == "identity"
    with pytest.raises(ValueError):
        unit("nm").convert(Decimal("0.0000000001"))
    assert {item.quantity for item in UNITS.values()} >= {"mass", "length", "time", "power"}


def test_units_cover_every_quantity_type_that_contracts_declare() -> None:
    declared = [
        extensions(field)["units"]
        for contract in registered_contracts()
        for table in contract.tables
        for field in table.fields
        if "units" in extensions(field)
    ] + [EXAMPLES["kn.units"]]
    for units in declared:
        converter = unit(units["originalUnit"])
        assert converter is not None
        assert (converter.quantity, converter.normalized) == (
            units["quantityType"],
            units["normalizedUnit"],
        )


def test_valid_to_follows_valid_from() -> None:
    record = mapped(until="01.01.2012")
    statement = record.delivery.statements[0]
    assert statement.valid_to is not None and statement.valid_from is not None
    assert statement.valid_to.at - statement.valid_from.at > timedelta(0)


def test_mapping_and_curated_rows_set_revision_kind() -> None:
    declared = rules(
        fields=[
            *mapping()["fields"][:1],
            {
                "native": "mass",
                "field_id": "fixture.record.mass",
                "unit": "g",
                "revision_kind": "scheduled",
            },
            *mapping()["fields"][2:],
        ]
    )
    mapped_rule = map_record(
        declared, context(), NativeRecord("/records/0", native(), "uk", "satellite")
    )
    assert isinstance(mapped_rule, MappedRecord)
    assert mass_statement(mapped_rule).revision_kind == "scheduled"
    curated = map_record(
        rules(),
        context(),
        NativeRecord("/records/0", native(revision_kind="scheduled"), "uk", "satellite"),
    )
    assert isinstance(curated, MappedRecord)
    mass = next(
        item for item in curated.delivery.statements if item.field_id == "fixture.record.mass"
    )
    assert mass.revision_kind == "scheduled"
    unknown = NativeRecord("/records/0", native(revision_kind="later"), "uk", "satellite")
    assert problems(unknown) == (Problem("value_invalid", "revision_kind"),)
    omitted = mapped()
    assert mass_statement(omitted).revision_kind is None


def test_duplicate_public_identifier_spellings_quarantine_only_their_record() -> None:
    identifier = mapping()["identifiers"][0]
    alias = {**identifier, "native": "other", "namespace": "space.spacecraft.cospar_id"}
    row = NativeRecord("/records/0", native(other="2011-044a"), "uk", "satellite")
    assert problems(row, identifiers=[identifier, alias]) == (Problem("value_invalid"),)
