"""The writer of the canonical space tables, through the curated method, reviews and rebuilds.

`SpaceSource` compares the stored rows with a complete projection after each step.
"""

import json
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa

from kn import operations
from kn.contracts.physical import extensions
from kn.contracts.registry import registered_contracts
from kn.contracts.row_keys import row_key
from kn.domains.space.contract import space_contract
from kn.domains.space.schema import CONTRACT_ID, TABLES
from kn.evidence.ranking import RankTable
from kn.evidence.store import evidence_tables
from kn.identity import store
from kn.identity.events import event
from kn.identity.journal import Journal, LockedJournal
from kn.identity.model import Assignment, Merge, Reclassify, Retire, SourceKey, Split, Unlink
from kn.instants import utc
from kn.review.journal import Journal as ReviewJournal
from kn.review.targets import ContractResolver
from kn.semantic.classification import tag_table
from kn.sources.ranks import Override
from tests.engine.conftest import ProfileFile
from tests.engine.space_source import (
    SpaceSource,
    cited,
    every_table,
    is_relation,
    mapping,
    native,
    number,
    only,
    record,
    stated,
)
from tests.engine.test_curated_run import profile as profile
from tests.engine.test_retired_records import _change
from tests.engine.test_snapshot import rows
from tests.integration.review_fixtures import approve
from tests.sources.lifecycle_support import SOURCE

# Two reviewed concepts of the space role scheme, by the code of the fixture.
CODES = {"OP": "space.organization_roles.END_USER", "MF": "space.organization_roles.FINANCE"}
SPECS = {table.name: table for table in TABLES}
INCOMPLETE = ["row_incomplete"]
# Text that compression does not bring below the size of an index entry.
LONG_TEXT = "".join(sha256(bytes([item])).hexdigest() for item in range(100))
QUALIFIED = {
    "contract_award": ("stated_value", ("currency", "financial_basis")),
    "facility": ("geometry", ("geometry_precision", "geometry_source")),
}


@pytest.fixture
def source(
    engine: sa.Engine,
    profile: ProfileFile,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> SpaceSource:
    from kn.domains.space.space_fixture import FINGERPRINT

    config = profile.config
    config["parse"].update(
        entry_point="kn.domains.space.space_fixture:parse", schema_fingerprint=FINGERPRINT
    )
    config["mapping"] = mapping()
    config["quality"].update(required_fields=["id"], ranges=[])
    profile.save()
    monkeypatch.setattr(operations, "engine_from_env", lambda role="reader": engine)
    ranks = RankTable((Override(source_id="space:row-4", rank="first_party"),))
    monkeypatch.setattr(RankTable, "read", lambda: ranks)
    return SpaceSource(engine, tmp_path, profile, caplog)


def _with(records: list[dict[str, Any]], key: str, **values: Any) -> list[dict[str, Any]]:
    """The records with other values of one of them, by column of the table that it is named after."""
    named = {native(key.partition("|")[0], name): value for name, value in values.items()}
    return [{**item, **named} if item["id"] == key else item for item in records]


def _again(table: str, key: str, **values: Any) -> dict[str, Any]:
    """Another record of a table."""
    item = {**record(SPECS[table]), "id": key}
    return {**item, **{native(table, name): value for name, value in values.items()}}


def _ended(result: dict[str, Any]) -> tuple[str, list[str]]:
    return result["status"], result["quality"]["conditions"]


def _expected(source: SpaceSource, field: Any, value: Any) -> Any:
    if value is None:
        return None
    value = value[0] if isinstance(value, list) else value
    if is_relation(field.name):
        return source.owner(value)
    if field.logical == "timestamp":
        return utc(value)
    return number(value) if field.logical == "number" else value


@pytest.mark.heavy
def test_every_table_is_filled_once_and_rebuilt_alike(source: SpaceSource) -> None:
    records = every_table()
    assert _ended(source.load(records)) == ("success", [])
    filled = source.tables()
    evidence = evidence_tables()
    claims = {row["claim_key"]: row for row in rows(source.engine, evidence["claims"])}
    for item in records:
        table = SPECS[item["id"]]
        (row,) = filled[table.name]
        for field in stated(table):
            if not field.spatial:
                value = item[native(table.name, field.name)]
                assert row[field.name] == _expected(source, field, value), field.name
        if table.kind != "observation":
            assert row["kn_id"] == source.owner(table.name)
            continue
        claim = claims[row["claim_id"]]
        assert (claim["source_version_id"], claim["evidence_id"]) == (
            row["source_version_id"],
            row["evidence_id"],
        )
        (key,) = [f for f in space_contract().table(table.name).fields if f.primary_key]
        kind = extensions(key)["key"]["kinds"][0]
        stated_row = {
            **row,
            "geometry": "SRID=4326;" + str(item.get(native(table.name, "geometry"))),
        }
        assert row[key.name] == row_key(space_contract(), kind, stated_row)
    assert filled["system_band_assignment"][0]["ieee_band"] == "Ku"

    assert source.load(records)["status"] == "not_modified"
    source.load([*records, _again("program", "program|2", name="Other") | {"object": "program-2"}])
    after = source.tables()
    assert len(after.pop("program")) == 2
    assert after == {name: found for name, found in filled.items() if name != "program"}
    source.rebuilds_alike()


def test_a_change_updates_a_row_and_a_new_record_adds_a_reading(source: SpaceSource) -> None:
    records = only("organization_alias", "service", "tariff_observation", "program")
    source.load(records)
    before = source.tables()
    records = _with(records, "organization", legal_name="Renamed")
    records = _with(records, "organization_alias", alias=["A", "B"])
    records = _with(records, "service", provider_kn_id="program")
    records = _with(records, "tariff_observation", recurring_amount=60)
    records.append(_again("tariff_observation", "tariff_observation|2026-02", recurring_amount=70))
    assert _ended(source.load(records)) == ("success", [])
    after = source.tables()
    assert after["organization"][0]["legal_name"] == "Renamed"
    assert after["organization"][0]["fact_digest"] != before["organization"][0]["fact_digest"]
    assert [row["alias"] for row in after["organization_alias"]] == ["A", "B"]
    assert after["service"][0]["provider_kn_id"] == source.owner("program")
    assert rows(source.engine, evidence_tables()["review_items"]) == []
    amounts = sorted(row["recurring_amount"] for row in after["tariff_observation"])
    assert amounts == [60, 70]
    assert after["tariff_plan"] == before["tariff_plan"]
    source.rebuilds_alike()


def test_a_scheduled_change_keeps_the_reading_before_it(source: SpaceSource) -> None:
    records = only("tariff_observation")
    source.load(records)
    planned = _with(records, "tariff_observation", recurring_amount=60)
    source.load(_revised(planned, "scheduled"))
    assert _amounts(source) == [(number(2.5), "USD"), (60, "USD")]
    # A correction of the planned reading leaves the one before it.
    source.load(_revised(_with(planned, "tariff_observation", currency="EUR"), "correction"))
    assert _amounts(source) == [(number(2.5), "USD"), (60, "EUR")]
    source.rebuilds_alike()


def _revised(records: list[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
    """The tariff record states that all its changes are of this kind."""
    return [
        {**item, "revision_kind": kind} if item["id"] == "tariff_observation" else item
        for item in records
    ]


def _amounts(source: SpaceSource) -> list[tuple[Any, str]]:
    found = source.tables()["tariff_observation"]
    return sorted((row["recurring_amount"], row["currency"]) for row in found)


def test_a_review_of_a_replaced_row_has_no_target_after_a_rebuild(source: SpaceSource) -> None:
    records = only("tariff_observation")
    source.load(records)
    resolver = ContractResolver.registered(registered_contracts())
    dataset = resolver.dataset(CONTRACT_ID, "tariff_observation")
    log = ReviewJournal(source.root, "space")
    (row,) = source.tables()["tariff_observation"]
    with source.engine.begin() as connection:
        replaced = approve(connection, log, resolver, dataset.target(row, "factual"))
    source.load(_with(records, "tariff_observation", recurring_amount=60))
    (row,) = source.tables()["tariff_observation"]
    with source.engine.begin() as connection:
        current = approve(connection, log, resolver, dataset.target(row, "factual"))
    source.rebuilds_alike()
    report = Path(json.loads(source.caplog.records[-1].message)["verification_replay"])
    entries = json.loads(report.read_text(encoding="ascii"))
    states = {item["target_id"]: item["state"] for item in entries}
    assert states[replaced.target.target_id] == "orphan"
    assert states[current.target.target_id] == "applied"


@pytest.mark.heavy
def test_a_merge_and_a_split_move_the_rows_of_an_object(source: SpaceSource) -> None:
    def vehicle(number: int) -> dict[str, Any]:
        """Another vehicle, which the capacity of the same number describes."""
        return _again("launch_vehicle", f"vehicle-{number}") | {"object": f"vehicle-{number}"}

    capacity = _again("launch_performance", "capacity-2", vehicle_kn_id="vehicle-2")
    source.load(
        [
            *_with(
                only("launch_event", "launch_performance"),
                "launch_event",
                vehicle_kn_id="vehicle-2",
            ),
            *(vehicle(number) for number in (2, 3, 4)),
            capacity,
        ]
    )
    kept, merged = source.owner("launch_vehicle"), source.owner("vehicle-2")
    _change(source.engine, source.root, Merge(kn_id=merged, survivor=kept))
    source.stays_projected()
    assert merged not in str(source.tables())
    assert _named(source, "launch_performance", "vehicle_kn_id") == [kept, kept]
    assert _named(source, "launch_event", "vehicle_kn_id") == [kept]

    parts = [source.owner("vehicle-3"), source.owner("vehicle-4")]
    state = Journal(source.root).state()
    given = tuple(
        Assignment(item_id=key, successor=parts["vehicle-2" in str(held.event.payload)])
        for key, held in state.owned(kept).items()
    )
    _change(
        source.engine, source.root, Split(kn_id=kept, successors=tuple(parts), assignments=given)
    )
    source.stays_projected()
    assert _named(source, "launch_vehicle", "kn_id") == sorted(parts)
    # No source says which part a reference means, so it keeps the object that it named.
    assert _named(source, "launch_performance", "vehicle_kn_id") == sorted([kept, merged])
    source.rebuilds_alike()


def _named(source: SpaceSource, table: str, column: str) -> list[str]:
    return sorted(row[column] for row in source.tables()[table])


def test_an_object_has_rows_only_in_the_tables_of_its_classes(source: SpaceSource) -> None:
    source.load(only("constellation_service_tag", "orbital_shell"))
    change = Reclassify(
        kn_id=source.owner("constellation"),
        added="space.ontology.Program",
        ended="space.ontology.Constellation_Fleet",
    )
    _change(source.engine, source.root, change)
    source.stays_projected()
    found = source.tables()
    assert (found["constellation"], found["constellation_service_tag"]) == ([], [])
    assert len(found["orbital_shell"]) == 1

    # A class that one record states goes when that record leaves the object.
    service = {**_again("service", "other"), "object": "constellation"}
    source.load([*only("constellation_service_tag", "orbital_shell", "service"), service])
    kept = source.owner("constellation")
    assert kept in _named(source, "service", "kn_id")
    _unlink(source, "other", kept)
    assert kept not in _named(source, "service", "kn_id")
    source.stays_projected()
    source.rebuilds_alike()


def _unlink(source: SpaceSource, key: str, kn_id: str) -> None:
    """What an identity decision does to a record that describes another object."""
    at = datetime.now(UTC)
    payload = Unlink(record=SourceKey(source=SOURCE, key=key), kn_id=kn_id)

    def write(locked: LockedJournal) -> None:
        details = {"occurred_at": at, "actor": "fixture", "reason": "Fixture"}
        locked.append(event(payload, previous=locked.head, evidence="archive:r", **details))

    with source.engine.begin() as connection:
        store.apply(connection, Journal(source.root), write)


def test_a_withdrawn_capture_leaves_only_what_another_one_states(source: SpaceSource) -> None:
    partly = _again("tariff_observation", "partly")
    records = [*only("service_metric", "tariff_observation", "constellation"), partly]
    source.load(records)
    first = source.tables()
    renamed = _with(records, "organization", legal_name="Renamed", website=None)
    renamed = _with(renamed, "service_metric", value_max=9)
    del partly[native("tariff_observation", "promotion")]
    source.load([item for item in renamed if item["id"] not in {"tariff_observation", "program"}])
    before = source.tables()
    source.caplog.clear()
    source.purge(1)
    # The kept page does not state the promotion that the row of the record showed.
    assert '"fields": ["promotion"]' in source.caplog.text
    after = source.tables()
    gone = {"tariff_observation", "program"}
    assert {name for name, found in first.items() if found and not after[name]} == gone
    assert after["organization"][0]["legal_name"] == "Renamed"
    kept = evidence_tables()["evidence_records"]
    cited = {row["evidence_id"] for row in rows(source.engine, kept)}
    for name, found in after.items():
        assert {row["evidence_id"] for row in found if "evidence_id" in row} <= cited, name
    assert before["service_metric"][0]["value_max"] == after["service_metric"][0]["value_max"] == 9
    source.rebuilds_alike()
    source.purge(2)
    assert not any(source.tables().values())


@pytest.mark.heavy
def test_an_incomplete_reading_has_no_row_and_is_reported(source: SpaceSource) -> None:
    records = every_table()
    wrong: dict[str, dict[str, Any]] = {
        "tariff_observation": {"recurring_cadence": None},
        "service_metric": {"metric": None},
        "orbital_shell": {"basis": "guessed"},
        "coverage_observation": {"geometry": "POINT(30 50)"},
        "delivery_path_segment": {"ordinal": 1.5},
        "system_band_assignment": {"frequency_low_hz": 15_000_000_000},
        "spacecraft_identifier": {"scheme": ["norad", "cospar"]},
        # Texts for which there is no key and no index entry. The other records still load.
        "launch_performance": {"conditions": "x" * 70_000},
        "organization_alias": {"alias": [LONG_TEXT]},
        "orbital_element_set": {"catalog_id": LONG_TEXT},
        "space_weather_alert": {"valid_to": "2026-01-01T00:00:00Z"},
    }
    for key, values in wrong.items():
        records = _with(records, key, **values)
    partial = {
        "facility": ({"geometry": "nowhere"}, {"geometry"}),
        "spacecraft": ({"catalog_status": "lost"}, {"catalog_status"}),
        "terminal_model": ({"mass_basis": None}, {"mass_kg", "mass_basis"}),
    }
    for key, (values, _) in partial.items():
        records = _with(records, key, **values)
    # Another record states the basis of a mass that it does not state.
    basis = {native("terminal_model", "mass_basis"): "antenna"}
    records.append(
        cited({"_class": "terminal_model", "id": "t2", "object": "terminal_model", **basis})
    )
    assert _ended(source.load(records)) == ("partial", INCOMPLETE)
    found = source.tables()
    assert {name for name, rows_ in found.items() if not rows_} == set(wrong)
    for name, (_, columns) in partial.items():
        ((row,), spec) = found[name], SPECS[name]
        assert {item.name for item in stated(spec) if row[item.name] is None} == columns
    source.rebuilds_alike()
    assert _ended(source.load([*every_table(), records[-1]])) == ("success", [])
    assert all(source.tables().values())


def test_what_qualifies_a_value_comes_from_the_record_that_states_it(source: SpaceSource) -> None:
    def part(table: str, key: str, **values: Any) -> dict[str, Any]:
        return _again(table, key, **values) | {"object": table}

    others = [item for item in only("contract_award", "facility") if item["id"] not in QUALIFIED]
    amount = part("contract_award", "amount", currency=None, financial_basis=None)
    currency = part("contract_award", "currency", stated_value=None, currency="EUR")
    point = part("facility", "point", geometry_precision=None, geometry_source=None)
    survey = part("facility", "survey", geometry=None, geometry_source="Other survey")
    records = [*others, amount, currency, point, survey]
    assert _ended(source.load(records)) == ("partial", INCOMPLETE)
    for table, (value, qualifiers) in QUALIFIED.items():
        (row,) = source.tables()[table]
        assert row[value] is not None
        assert {name: row[name] for name in qualifiers} == dict.fromkeys(qualifiers)
    # The source of the value states its currency later, and a point outside the Earth is no place.
    amount |= {native("contract_award", "currency"): "EUR"}
    point |= {native("facility", "geometry"): "POINT(500 100)"}
    assert _ended(source.load(records)) == ("partial", INCOMPLETE)
    (award,), (facility,) = (source.tables()[table] for table in QUALIFIED)
    assert (award["stated_value"], award["currency"]) == (number(2.5), "EUR")
    assert (facility["geometry"], facility["geometry_source"]) == (None, "Other survey")
    source.rebuilds_alike()


def test_an_observation_never_keeps_the_object_of_an_earlier_version(source: SpaceSource) -> None:
    """A source can name an object that KN does not know yet, and state new values with it."""
    records = only("tariff_observation")
    source.load(records)
    # A list can name one object twice.
    twice = ["later", "later"]
    unknown = _with(records, "tariff_observation", plan_kn_id=twice, recurring_amount=99)
    unresolved = ["relation_unresolved", "row_incomplete"]
    status, conditions = _ended(source.load(unknown))
    assert (status, sorted(conditions)) == ("partial", unresolved)
    assert source.tables()["tariff_observation"] == []
    source.rebuilds_alike()
    plan = {**_again("tariff_plan", "later"), "object": "later"}
    assert _ended(source.load([*unknown, plan])) == ("success", [])
    (row,) = source.tables()["tariff_observation"]
    assert (row["plan_kn_id"], row["recurring_amount"]) == (source.owner("later"), 99)
    source.rebuilds_alike()


def test_an_observation_keeps_an_object_that_a_person_retired(source: SpaceSource) -> None:
    """The source states the same object, and the retirement does not change that."""
    records = only("tariff_observation")
    source.load(records)
    service = source.owner("service")
    _change(source.engine, source.root, Retire(kn_id=service))
    for amount in (2.5, 99):
        changed = _with(records, "tariff_observation", recurring_amount=amount)
        page = [*changed, {**_again("program", f"other-{amount}"), "object": "other"}]
        status, conditions = _ended(source.load(page))
        assert (status, conditions) == ("partial", ["relation_unresolved"])
        (row,) = source.tables()["tariff_observation"]
        assert (row["service_kn_id"], row["recurring_amount"]) == (service, number(amount))
    source.rebuilds_alike()


def test_two_records_of_one_grain_keep_their_rows(source: SpaceSource) -> None:
    indexed = [table for table in TABLES if table.indexes and table.kind == "observation"]
    twins = [_again(table.name, f"{table.name}|2") for table in indexed]
    other = _again("spacecraft_identifier", "identifier-2") | {"object": "spacecraft-2"}
    assert _ended(source.load([*every_table(), *twins, other])) == ("success", [])
    found = source.tables()
    assert {name for name, rows_ in found.items() if len(rows_) == 2} == {
        *(table.name for table in indexed),
        "spacecraft_identifier",
    }


def test_a_mapped_source_classifies_its_objects_and_reports_an_unknown_code(
    source: SpaceSource,
) -> None:
    scheme = "space.organization_roles"
    config = source.profile.config["mapping"]
    config["fields"].append(
        {
            "native": "roles",
            "field_id": f"classification.{scheme}.scheme",
            "cardinality": "many",
        }
    )
    config["codes"] = [
        {"native": "roles", "code": code, "concept": concept, "mapping_type": "exactMatch"}
        for code, concept in CODES.items()
    ]
    source.profile.save()
    (organization,) = only("organization")
    assert _ended(source.load([organization | {"roles": ["OP", "MF"]}])) == ("success", [])
    assert _tagged(source) == {(source.owner("organization"), item) for item in CODES.values()}
    unknown = ("partial", ["classification_unknown"])
    assert _ended(source.load([organization | {"roles": ["OP", "ACQ"]}])) == unknown
    assert _tagged(source) == {(source.owner("organization"), CODES["OP"])}
    source.rebuilds_alike()
    assert _tagged(source) == {(source.owner("organization"), CODES["OP"])}


def _tagged(source: SpaceSource) -> set[tuple[str, str]]:
    return {
        (row["entity_id"], row["concept_id"])
        for row in rows(source.engine, tag_table(), "concept_id")
    }
