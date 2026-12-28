"""An imported claim has the validity interval that its package states."""

from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.engine import Connection

from kn.contracts.model import canonical
from kn.interchange import importer
from kn.interchange.import_model import PACKAGE_CODE, WAITING_CODE
from kn.interchange.import_read import open_package
from tests.integration.stated_source import evidence_rows as _rows
from tests.integration.stated_source import instance_paths as _package_paths
from tests.integration.test_emptied_observations import (
    CONTRACT,
    FIRST,
    HUNDRED,
    ONE,
    SECOND,
    THIRD,
    A,
    B,
    Fixture,
    _import,
    _objects,
    _package,
    _reading,
    _sealed,
)
from tests.integration.test_package_corrections import _rebuilds_give
from tests.interchange.builders import ORG
from tests.interchange.test_package_export import _field

START, END, LATER_END = (
    "2026-01-01T00:00:00Z",
    "2026-07-01T00:00:00Z",
    "2026-09-01T00:00:00.500000Z",
)
NAME = "organization.name"
QUANTITY, PRICE = "stock.quantity", "price.unit_price"

type Interval = tuple[str | None, str | None] | None
type Intervals = dict[tuple[str, str], Interval]
STATED: Intervals = {
    (NAME, "{}"): (START, None),
    (QUANTITY, canonical(A)): (None, END),
    (QUANTITY, canonical(B)): None,
    (PRICE, canonical(ONE)): (START, END),
    (PRICE, canonical(HUNDRED)): (START, None),
}


@pytest.fixture
def receiver(
    seeded_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Fixture:
    return seeded_connection, _package_paths(monkeypatch, tmp_path), tmp_path


def _records(intervals: Intervals = STATED, at: str = FIRST) -> list[dict[str, Any]]:
    """An object field, two stock readings and two price breaks. One break has no price."""
    objects = _objects()
    readings = [
        _reading(QUANTITY, 40, A, at),
        _reading(QUANTITY, 7, B, at),
        _reading(PRICE, "0.42", ONE, at),
        _reading(PRICE, "0.31", HUNDRED, at),
    ]
    del readings[3]["fields"][0]["value"]
    readings[3]["fields"][0]["missing_reason"] = "requires_vendor_quote"
    organization = next(item for item in objects if item["kn_id"] == ORG)
    for field in (_field(organization, NAME), *(item["fields"][0] for item in readings)):
        interval = intervals[field["field_id"], canonical(field.get("conditions") or {})]
        if interval is not None:
            field["validity"] = dict(zip(("valid_from", "valid_to"), interval, strict=True))
    return objects + readings


def _exported(connection: Connection) -> Intervals:
    """The interval of each field that the next export states."""
    found: Intervals = {}
    for record in open_package(_package(connection), CONTRACT).records:
        for field in record["fields"]:
            stated = field.get("validity")
            key = field["field_id"], canonical(field.get("conditions") or {})
            if key in STATED:
                found[key] = stated and (stated["valid_from"], stated["valid_to"])
    return found


def test_an_interval_returns_through_export_and_import(
    receiver: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    connection, data, folder = receiver
    source = _sealed(folder, "source", _records(), FIRST)
    with connection.begin_nested() as first, monkeypatch.context() as other:
        other.setenv("KN_RAW_ARCHIVE_DIR", str(folder / "first-archive"))
        other.setenv("KN_RAW_INDEX_DIR", str(folder / "first-index"))
        _import((connection, folder / "first", folder), source)
        assert _exported(connection) == STATED
        exported = folder / "exported.zip"
        exported.write_bytes(_package(connection))
        documents = open_package(exported.read_bytes(), CONTRACT).records
        first.rollback()
    _import(receiver, exported)
    assert open_package(_package(connection), CONTRACT).records == documents
    assert _exported(connection) == STATED
    assert _import(receiver, exported) == 0
    _rebuilds_give(connection, data, _rows(connection))


@pytest.mark.parametrize("at", [FIRST, SECOND], ids=["same-fetch", "later-fetch"])
def test_a_package_that_changes_only_intervals_is_current(receiver: Fixture, at: str) -> None:
    connection, data, folder = receiver
    first = _sealed(folder, "first", _records(), FIRST)
    changed: Intervals = {
        **STATED,
        (QUANTITY, canonical(A)): (None, LATER_END),
        (QUANTITY, canonical(B)): (START, None),
        (PRICE, canonical(ONE)): None,
        (PRICE, canonical(HUNDRED)): (START, LATER_END),
    }
    second = _sealed(folder, "second", _records(changed, at), SECOND)
    _import(receiver, first)
    assert _import(receiver, second) == 4
    assert _exported(connection) == changed
    rows = _rows(connection)
    assert (_import(receiver, first), _import(receiver, second)) == (0, 0)
    assert _exported(connection) == changed
    assert _rows(connection)["claims"] == rows["claims"]
    _rebuilds_give(connection, data, _rows(connection))


@pytest.mark.parametrize("code", [PACKAGE_CODE, WAITING_CODE], ids=["first-rule", "waiting-rule"])
def test_a_package_of_an_earlier_import_rule_replays_without_its_intervals(
    receiver: Fixture, monkeypatch: pytest.MonkeyPatch, code: str
) -> None:
    """Its claims have none, and a new export of the same claims corrects them."""
    connection, data, folder = receiver
    old = _sealed(folder, "old", _records(), FIRST)
    with monkeypatch.context() as patched:
        patched.setattr(importer, "capture_code", lambda _: code)
        _import(receiver, old)
    assert set(_exported(connection).values()) == {None}
    _rebuilds_give(connection, data, _rows(connection))
    assert _import(receiver, old) == 0
    _rebuilds_give(connection, data, _rows(connection))
    assert _import(receiver, _sealed(folder, "new", _records(), THIRD)) == 4
    assert _exported(connection) == STATED
    _rebuilds_give(connection, data, _rows(connection))


@pytest.mark.parametrize("earlier", [False, True], ids=["present-rule", "waiting-rule"])
def test_a_waiting_empty_statement_follows_the_rule_of_its_own_package(
    receiver: Fixture, monkeypatch: pytest.MonkeyPatch, earlier: bool
) -> None:
    connection, data, folder = receiver
    empty = _reading(QUANTITY, None, A, SECOND)
    empty["fields"][0]["validity"] = {"valid_from": SECOND, "valid_to": None}
    delta = _sealed(folder, "delta", [*_objects(), empty], SECOND)
    with monkeypatch.context() as patched:
        if earlier:
            patched.setattr(importer, "capture_code", lambda _: WAITING_CODE)
        _import(receiver, delta)
    _import(receiver, _sealed(folder, "full", _records(), FIRST))
    expected = None if earlier else (SECOND, None)
    assert _exported(connection) == STATED | {(QUANTITY, canonical(A)): expected}
    _rebuilds_give(connection, data, _rows(connection))
