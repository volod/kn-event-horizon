"""A package that empties a conditioned observation clears that reading and no other."""

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.contracts.model import canonical
from kn.db.rebuild import rebuild
from kn.engine import loader
from kn.engine.claim_withdrawals import preserve
from kn.evidence.ranking import Audience
from kn.evidence.read import claims
from kn.evidence.records import Time
from kn.evidence.store import evidence_tables
from kn.evidence.values import TextValue
from kn.identity.journal import Journal
from kn.identity.model import SourceKey
from kn.identity.tracking.delivery import Delivery, SetItem, SetStatement, Statement
from kn.identity.tracking.writer import track
from kn.interchange import importer
from kn.interchange.errors import InterchangeError
from kn.interchange.export.observations import WITHDRAWN_CONDITIONS
from kn.interchange.export.package import build_package
from kn.interchange.export.query import read_snapshot
from kn.interchange.import_identity import object_source
from kn.interchange.import_known import at_import
from kn.interchange.import_model import PACKAGE_CODE
from kn.interchange.import_read import open_package, seal_package
from kn.interchange.import_values import fetched_at
from kn.interchange.importer import import_package
from kn.interchange.load import load
from kn.quality.project_root import discover_project_root
from tests.integration.test_interchange_import import _package_paths, _settle
from tests.integration.test_interchange_observation_export import (
    _observation,
    _offer,
    _organization,
    _part,
    _stated,
)
from tests.integration.test_package_corrections import _interrupted, _rebuilds_give, _rows
from tests.interchange.builders import OFFER, PART
from tests.interchange.supply_package import PRODUCER
from tests.sample_keys import archive_id

CONTRACT = load(discover_project_root())
FIRST, SECOND, THIRD = "2026-02-01T00:00:00Z", "2026-03-01T00:00:00Z", "2026-04-01T00:00:00Z"
A, B = {"warehouse": "a"}, {"warehouse": "b"}
VOLTAGE = {"parameter": "voltage"}
ONE, HUNDRED = {"break_qty": 1}, {"break_qty": 100}
FULL = {
    ("stock.quantity", canonical(A)): 40,
    ("stock.quantity", canonical(B)): 7,
    ("price.unit_price", canonical(ONE)): "0.42",
    ("price.unit_price", canonical(HUNDRED)): "0.31",
}
EMPTIED = FULL | {
    ("stock.quantity", canonical(A)): "source_empty",
    ("price.unit_price", canonical(ONE)): "source_empty",
}

type Fixture = tuple[Connection, Path, Path]


@pytest.fixture
def instance(
    seeded_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Fixture:
    return seeded_connection, _package_paths(monkeypatch, tmp_path), tmp_path


def _reading(field_id: str, value: object, conditions: dict[str, Any], at: str) -> dict[str, Any]:
    """One observation of the offer that states one field. No value is an emptied field."""
    field = _stated(field_id, value, conditions=conditions, at=at)
    field["provenance"]["record_version"] = at
    if value is None:
        del field["value"]
        field |= {"change": "emptied", "missing_reason": "source_empty"}
    class_id = "core.stock_observation" if field_id[:5] == "stock" else "core.price_observation"
    return _observation(class_id, OFFER, "core.supplier_offer", [field])


def _objects() -> list[dict[str, Any]]:
    return [_organization(CONTRACT), _part(CONTRACT, PART, "LM358DR"), _offer(CONTRACT)]


def _full(at: str = FIRST) -> list[dict[str, Any]]:
    return _objects() + [
        _reading(field_id, value, json.loads(conditions), at)
        for (field_id, conditions), value in FULL.items()
    ]


def _delta(at: str = SECOND) -> list[dict[str, Any]]:
    return [
        *_objects(),
        _reading("stock.quantity", None, A, at),
        _reading("price.unit_price", None, ONE, at),
    ]


def _sealed(folder: Path, name: str, records: list[dict[str, Any]], as_of: str) -> Path:
    path = folder / f"{name}.zip"
    path.write_bytes(seal_package(records, CONTRACT, producer=PRODUCER, as_of=as_of))
    return path


def _packages(folder: Path) -> dict[str, Path]:
    return {
        "full": _sealed(folder, "full", _full(), FIRST),
        "delta": _sealed(folder, "delta", _delta(), SECOND),
    }


def _import(instance: Fixture, path: Path) -> int:
    connection, data, _ = instance
    return int(str(import_package(path, data, connection=connection, producer=PRODUCER)["claims"]))


def _package(connection: Connection) -> bytes:
    snapshot = read_snapshot(connection, "internal")
    return build_package(
        snapshot, CONTRACT, Audience(), producer_instance_id=PRODUCER, watermark=None
    )


def _documents(connection: Connection) -> list[dict[str, Any]]:
    """The observations of the next export."""
    opened = open_package(_package(connection), CONTRACT)
    return [item for item in opened.records if "subject_kn_id" in item]


def _readings(connection: Connection) -> dict[tuple[str, str], object]:
    """What the next export states for each field and condition set."""
    return {
        (field["field_id"], canonical(field.get("conditions") or {})): field.get(
            "value", field.get("missing_reason")
        )
        for item in _documents(connection)
        for field in item["fields"]
    }


def _facts(connection: Connection) -> list[tuple[str, ...]]:
    """Every fact version with its value and times, without the keys that follow the journal."""
    values = {
        item.key: canonical(item.value.model_dump(mode="json"))
        for item in claims(connection, evidence_tables())
    }
    table = evidence_tables()["canonical_facts"]
    return sorted(
        (
            *(str(row[name]) for name in ("kn_id", "field_id", "conditions_json", "outcome")),
            values.get(str(row["claim_key"]), str(row["unresolved_reason"])),
            str(row["knowledge_from"]),
            str(row["knowledge_to"]),
        )
        for row in connection.execute(sa.select(table)).mappings()
    )


@pytest.mark.parametrize(
    "order",
    [("full", "delta"), ("delta", "full"), ("delta", "full", "delta", "full")],
    ids=["in-order", "reordered", "repeated"],
)
def test_a_delta_empties_the_matching_reading_and_no_other_in_either_order(
    instance: Fixture, order: tuple[str, ...]
) -> None:
    connection, data, folder = instance
    paths = _packages(folder)
    with connection.begin_nested() as expected:
        for name in ("full", "delta"):
            _import((connection, folder / "in-order", folder), paths[name])
        documents, facts = _documents(connection), _facts(connection)
        expected.rollback()
    counts = [_import(instance, paths[name]) for name in order]
    assert _readings(connection) == EMPTIED
    assert _documents(connection) == documents
    assert _facts(connection) == facts
    assert not any(counts[2:])
    _rebuilds_give(connection, data, _rows(connection))
    assert _readings(connection) == EMPTIED


def test_an_exported_emptied_reading_returns_after_import(instance: Fixture) -> None:
    connection, _, folder = instance
    paths = _packages(folder)
    with connection.begin_nested() as source:
        for name in ("full", "delta"):
            _import((connection, folder / "source", folder), paths[name])
        exported = _package(connection)
        documents = _documents(connection)
        source.rollback()
    again = folder / "exported.zip"
    again.write_bytes(exported)
    # The importing instance has the readings that the source emptied since.
    _import(instance, paths["full"])
    assert _readings(connection) == FULL
    assert _import(instance, again) == 2
    assert _documents(connection) == documents
    assert _readings(connection) == EMPTIED


def test_an_exported_emptied_reading_is_not_current_in_an_empty_instance(
    instance: Fixture,
) -> None:
    """A first import has no value to clear. A value of an earlier package is then cleared."""
    connection, _, folder = instance
    empty = _sealed(folder, "empty", _delta(), SECOND)
    assert _import(instance, empty) == _import_objects_only(empty)
    assert _readings(connection) == {}
    general = _reading("stock.quantity", 3, {}, FIRST)
    _import(instance, _sealed(folder, "general", [*_objects(), general], FIRST))
    assert _readings(connection) == {("stock.quantity", "{}"): 3}


def _import_objects_only(path: Path) -> int:
    records = open_package(path.read_bytes(), CONTRACT).records
    return sum(len(item["fields"]) for item in records if "lifecycle" in item)


def test_only_the_waiting_fields_of_an_earlier_package_are_loaded_again(
    instance: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, _, folder = instance
    paths = _packages(folder)
    records = [*_delta(), _reading("stock.quantity", 9, B, SECOND)]
    _import(instance, _sealed(folder, "mixed", records, SECOND))
    real, seen = loader.track, []

    def counted(*given: Any, **named: Any) -> Any:
        seen.append((given[2].fetched_at, given[2].statements[0].field_id))
        return real(*given, **named)

    monkeypatch.setattr(loader, "track", counted)
    _import(instance, paths["full"])
    again = [field_id for at, field_id in seen if at == fetched_at(SECOND)]
    assert sorted(again) == ["price.unit_price", "stock.quantity"]


@pytest.mark.parametrize("at", [SECOND, THIRD])
def test_a_waiting_empty_statement_does_not_clear_a_value_that_is_not_older(
    instance: Fixture, at: str
) -> None:
    connection, data, folder = instance
    _import(instance, _packages(folder)["delta"])
    _import(instance, _sealed(folder, "later", _full(at), at))
    assert _readings(connection) == FULL
    _rebuilds_give(connection, data, _rows(connection))


def test_several_waiting_statements_apply_in_their_order(instance: Fixture) -> None:
    connection, data, folder = instance
    _import(instance, _sealed(folder, "third", _delta(THIRD), THIRD))
    _import(instance, _packages(folder)["delta"])
    _import(instance, _packages(folder)["full"])
    assert _readings(connection) == EMPTIED
    emptied = [
        item for item in claims(connection, evidence_tables()) if item.change_kind == "emptied"
    ]
    assert {item.evidence.fetched_at for item in emptied} == {fetched_at(SECOND)}
    _rebuilds_give(connection, data, _rows(connection))


def test_one_package_empties_a_reading_that_it_states_earlier(instance: Fixture) -> None:
    connection, data, folder = instance
    both = [*_full(), *_delta()[len(_objects()) :]]
    _import(instance, _sealed(folder, "both", both, SECOND))
    assert _readings(connection) == EMPTIED
    _rebuilds_give(connection, data, _rows(connection))


@pytest.mark.parametrize("rebuilt", [False, True])
def test_an_import_that_stopped_before_the_waiting_statement_is_completed(
    instance: Fixture, monkeypatch: pytest.MonkeyPatch, rebuilt: bool
) -> None:
    connection, data, folder = instance
    paths = _packages(folder)
    _import(instance, paths["delta"])
    real = loader.track

    def stopped(*given: Any, **named: Any) -> Any:
        statements = given[2].statements
        if statements and statements[0].value is None:
            raise RuntimeError("interrupted")
        return real(*given, **named)

    with monkeypatch.context() as patched:
        patched.setattr(loader, "track", stopped)
        with pytest.raises(RuntimeError, match="interrupted"), connection.begin_nested():
            _import(instance, paths["full"])
    if rebuilt:
        _settle(connection)
        rebuild(connection, data_dir=data)
    else:
        _import(instance, paths["full"])
    assert _readings(connection) == EMPTIED
    _rebuilds_give(connection, data, _rows(connection))


def test_a_withdrawn_package_does_not_stop_a_later_import(instance: Fixture) -> None:
    connection, data, folder = instance
    paths = _packages(folder)
    _import(instance, _sealed(folder, "objects", _objects(), FIRST))
    alone = _sealed(folder, "alone", _delta()[len(_objects()) :], SECOND)
    imported = import_package(alone, data, connection=connection, producer=PRODUCER)
    Archive.configured().withdraw(str(imported["path"]), "rights", fetched_at(THIRD))
    _import(instance, paths["full"])
    assert _readings(connection) == FULL
    _rebuilds_give(connection, data, _rows(connection))


def test_a_rebuild_completes_a_delta_whose_import_stopped_before_its_first_version(
    instance: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    connection, data, folder = instance
    paths = _packages(folder)
    with monkeypatch.context() as patched:
        patched.setattr(loader, "track", _interrupted)
        with pytest.raises(RuntimeError, match="interrupted"), connection.begin_nested():
            _import(instance, paths["delta"])
    _settle(connection)
    rebuild(connection, data_dir=data)
    _import(instance, paths["full"])
    assert _readings(connection) == EMPTIED


@pytest.mark.parametrize("mixed", [False, True], ids=["empties-only", "with-a-value"])
@pytest.mark.parametrize("full_first", [False, True], ids=["then-full", "after-full"])
@pytest.mark.parametrize("stop", [1, 2], ids=["before-any", "between-two"])
def test_a_rebuild_completes_the_empty_statements_of_an_import_that_stopped(
    instance: Fixture, monkeypatch: pytest.MonkeyPatch, mixed: bool, full_first: bool, stop: int
) -> None:
    """The archive names the import rule, so a rebuild knows that the statements are missing."""
    connection, data, folder = instance
    paths = _packages(folder)
    _import(instance, _sealed(folder, "objects", _objects(), FIRST))
    third = [_reading("stock.quantity", 9, {"warehouse": "c"}, SECOND)] if mixed else []
    delta = _sealed(folder, "stopped", [*_delta()[len(_objects()) :], *third], SECOND)
    real, empties = loader.track, []

    def stopped(*given: Any, **named: Any) -> Any:
        if given[2].statements[0].value is None:
            empties.append(given[2])
            if len(empties) == stop:
                raise RuntimeError("interrupted")
        return real(*given, **named)

    with monkeypatch.context() as patched:
        patched.setattr(loader, "track", stopped)
        with pytest.raises(RuntimeError, match="interrupted"), connection.begin_nested():
            _import(instance, delta)
    if full_first:
        _import(instance, paths["full"])
    _settle(connection)
    rebuild(connection, data_dir=data)
    if not full_first:
        _import(instance, paths["full"])
    expected = {("stock.quantity", canonical({"warehouse": "c"})): 9} if mixed else {}
    assert _readings(connection) == EMPTIED | expected
    _rebuilds_give(connection, data, _rows(connection))


def test_a_rebuild_repeats_an_import_that_recorded_no_waiting_statement(
    instance: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Imports before the waiting rule left the statement out, and their replay does the same."""
    connection, data, folder = instance
    paths = _packages(folder)
    with monkeypatch.context() as patched:
        patched.setattr(importer, "capture_code", lambda _: PACKAGE_CODE)
        patched.setattr(
            importer, "at_import", lambda state: replace(at_import(state), waits=lambda *_: False)
        )
        _import(instance, paths["delta"])
        _import(instance, paths["full"])
    assert _readings(connection) == FULL
    _rebuilds_give(connection, data, _rows(connection))


def test_an_empty_statement_about_an_unknown_subject_is_refused(instance: Fixture) -> None:
    """Leaving it out would let the value of an earlier package stay current without a report."""
    connection, _, folder = instance
    paths = _packages(folder)
    alone = _sealed(folder, "alone", _delta()[len(_objects()) :], SECOND)
    with pytest.raises(InterchangeError) as refused, connection.begin_nested():
        _import(instance, alone)
    assert refused.value.rule == "reference"
    _import(instance, paths["full"])
    _import(instance, alone)
    assert _readings(connection) == EMPTIED


def test_an_emptied_claim_without_conditions_keeps_those_of_its_value(instance: Fixture) -> None:
    """A package of the earlier form names no conditions on its emptied field."""
    connection, data, folder = instance
    kind = _stated("stock.kind", "on_hand", conditions=A)
    first = _reading("stock.quantity", 40, A, FIRST)
    first["fields"].append(kind)
    second = _reading("stock.quantity", None, A, SECOND)
    del second["fields"][0]["conditions"]
    second["fields"].append(kind)
    general = _reading("stock.quantity", 3, {}, FIRST)
    _import(instance, _sealed(folder, "first", [*_objects(), first, general], FIRST))
    _import(instance, _sealed(folder, "second", [*_objects(), second], SECOND))
    expected = {
        ("stock.kind", canonical(A)): "on_hand",
        ("stock.quantity", canonical(A)): "source_empty",
        ("stock.quantity", "{}"): 3,
    }
    assert _readings(connection) == expected
    # The same claim in the present form is a new version, and changes no reading.
    third = _reading("stock.quantity", None, A, SECOND)
    third["fields"].append(kind)
    _import(instance, _sealed(folder, "third", [*_objects(), third], THIRD))
    assert _readings(connection) == expected
    _rebuilds_give(connection, data, _rows(connection))


def test_an_emptied_claim_whose_value_was_withdrawn_is_a_reported_loss(instance: Fixture) -> None:
    """Nothing tells which reading it empties, and the one without conditions has a value."""
    connection, data, folder = instance
    kind = _stated("stock.kind", "on_hand", conditions=A)
    general = _reading("stock.quantity", 3, {}, FIRST)
    second = _reading("stock.quantity", None, A, SECOND)
    del second["fields"][0]["conditions"]
    second["fields"].append(kind)
    _import(instance, _sealed(folder, "general", [*_objects(), general], FIRST))
    value = _sealed(folder, "value", [_reading("stock.quantity", 40, A, FIRST)], FIRST)
    withdrawn = import_package(value, data, connection=connection, producer=PRODUCER)
    _import(instance, _sealed(folder, "second", [second], SECOND))
    archive = Archive.configured()
    metadata = archive.metadata(str(withdrawn["path"]))
    preserve(connection, archive, ((metadata.record_id, metadata.fetch_id),))
    archive.withdraw(metadata.record_id, "rights", fetched_at(THIRD))
    _settle(connection)
    rebuild(connection, data_dir=data)
    assert _readings(connection) == {
        ("stock.kind", canonical(A)): "on_hand",
        ("stock.quantity", "{}"): 3,
    }
    omitted = read_snapshot(connection, "internal").omissions
    assert [(item.reason, item.field_id) for item in omitted] == [
        (WITHDRAWN_CONDITIONS, "stock.quantity")
    ]


def test_a_set_that_lost_its_last_member_is_emptied_under_its_conditions(
    instance: Fixture,
) -> None:
    """The InvenTree import states a parameter as a set under the name of its template."""
    connection, data, folder = instance
    _import(instance, _sealed(folder, "objects", _objects(), FIRST))
    voltage = canonical(VOLTAGE)
    for at, values, expected in (
        (FIRST, ("3.3", "5"), None),
        (SECOND, ("3.3",), "3.3"),
        (THIRD, (), "source_empty"),
    ):
        _track_parameter(connection, data, at, values)
        if expected is not None:
            assert _readings(connection) == {("parameter.raw_value", voltage): expected}


def test_an_emptied_claim_keeps_the_conditions_through_an_earlier_empty_one(
    instance: Fixture,
) -> None:
    connection, data, folder = instance
    _import(instance, _sealed(folder, "objects", _objects(), FIRST))
    text = TextValue(text="3.3", language="und")
    for at, value, conditions in ((FIRST, text, VOLTAGE), (SECOND, None, {}), (THIRD, None, {})):
        # The event tells the two empty statements apart, so the second one is a claim too.
        event = Time(at=fetched_at(at), precision="day")
        _track(
            connection,
            data,
            at,
            statements=(
                Statement(
                    field_id="parameter.native_name",
                    value=value,
                    conditions=conditions,
                    event=event,
                    locator="/name",
                ),
            ),
        )
    assert len(claims(connection, evidence_tables())) == len(_objects()) + 3
    assert _readings(connection) == {("parameter.native_name", canonical(VOLTAGE)): "source_empty"}


def _track_parameter(connection: Connection, data: Path, at: str, values: tuple[str, ...]) -> None:
    members = tuple(
        SetItem(value=TextValue(text=value, language="und"), conditions=VOLTAGE, locator="/data")
        for value in values
    )
    stated = SetStatement(field_id="parameter.raw_value", locator="/data", items=members)
    _track(connection, data, at, sets=(stated,))


def _track(connection: Connection, data: Path, at: str, **stated: Any) -> None:
    """One delivery of a parameter of the part, as another source than a package states it."""
    parent = object_source(PRODUCER, PART)
    delivery = Delivery(
        record=SourceKey(source=parent.source, key="fixture-parameter"),
        parent=parent,
        ordering="fetch",
        fetch_id=archive_id(f"fetch-{at}"),
        archive_record_id=archive_id(f"record-{at}"),
        fetched_at=fetched_at(at),
        origin_uri="https://example.invalid/parameter/1",
        locator_kind="json_pointer",
        rights="permitted",
        code_digest="0" * 64,
        contract_digest="0" * 64,
        assertion_type="declared",
        evidence_class="primary",
        **stated,
    )
    track(connection, Journal(data), delivery, actor="fixture", clock=lambda: fetched_at(at))


def test_one_package_brings_a_value_and_its_later_empty_statement(
    instance: Fixture, caplog: pytest.LogCaptureFixture
) -> None:
    connection, data, folder = instance
    rows = [
        *_objects(),
        _reading("stock.quantity", None, A, SECOND),
        _reading("stock.quantity", 40, A, FIRST),
    ]
    path = _sealed(folder, "both", rows, SECOND)
    assert _import(instance, path) == _import_objects_only(path) + 2
    assert "withdrawn package" not in caplog.text
    _rebuilds_give(connection, data, _rows(connection))
