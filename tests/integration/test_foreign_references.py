"""A package of another producer names local objects, in its first import and in every replay."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.db.rebuild import rebuild
from kn.engine import loader
from kn.evidence.read import claims
from kn.evidence.store import evidence_tables
from kn.evidence.values import ObjectValue
from kn.identity.journal import Journal
from kn.identity.model import Merge
from kn.interchange.importer import import_package
from kn.interchange.load import load
from kn.interchange.package_records import object_source
from kn.quality.project_root import discover_project_root
from tests.integration.stated_records import part as _part
from tests.integration.stated_records import substitute as _substitute
from tests.integration.stated_source import evidence_rows as _rows
from tests.integration.stated_source import instance_paths as _package_paths
from tests.integration.stated_source import settle as _settle
from tests.integration.test_identity_lifecycle import _submit
from tests.integration.test_interchange_import import _LEI, _OTHER, _journal, _organization
from tests.integration.test_package_corrections import _rebuilds_give
from tests.interchange.builders import FETCHED, ORG, OTHER_PART, PART, stated
from tests.interchange.sealing import seal_package
from tests.interchange.supply_package import PRODUCER

CONTRACT = load(discover_project_root())
HOST = "other-host"
LATER = "2026-02-15T12:00:00Z"
MANUFACTURER = "part.manufacturer"

type Receiver = tuple[Connection, Path, Path]


@pytest.fixture
def receiver(
    seeded_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Receiver:
    return seeded_connection, _package_paths(monkeypatch, tmp_path), tmp_path


def _import(receiver: Receiver, *records: dict[str, Any], as_of: str = FETCHED) -> int:
    connection, data, folder = receiver
    path = folder / "package.zip"
    path.write_bytes(seal_package(records, CONTRACT, producer=HOST, as_of=as_of))
    imported = import_package(path, data, connection=connection, producer=PRODUCER)
    assert imported["same_producer"] is False
    return int(str(imported["claims"]))


def _local(receiver: Receiver, kn_id: str) -> str:
    found = Journal(receiver[1]).state().link_owner(object_source(HOST, kn_id))
    assert found is not None and found != kn_id
    return found


def _objects(connection: Connection) -> list[tuple[str, str, str]]:
    """The owner, the field and the object of each claim that names an object."""
    return sorted(
        (item.kn_id, item.field_id, item.value.kn_id)
        for item in claims(connection, evidence_tables())
        if isinstance(item.value, ObjectValue)
    )


def _made(kn_id: str, mpn: str, maker: str, at: str = FETCHED) -> dict[str, Any]:
    record = _part(CONTRACT, kn_id, mpn)
    field = stated(MANUFACTURER, "added", value=maker)
    field["provenance"]["fetched_at"] = at
    record["fields"].append(field)
    return record


def _package(organization: dict[str, Any]) -> tuple[dict[str, Any], ...]:
    # The class files put the parts before the organization that they name.
    return (
        _made(PART, "LM358DR", ORG),
        _part(CONTRACT, OTHER_PART, "LM358PWR"),
        organization,
        _substitute(OTHER_PART, "drop_in", "manufacturer"),
    )


def _expected(receiver: Receiver, maker: str) -> list[tuple[str, str, str]]:
    part, other = _local(receiver, PART), _local(receiver, OTHER_PART)
    return sorted(
        [
            (part, MANUFACTURER, maker),
            (part, "substitute.source_part", part),
            (part, "substitute.target_part", other),
        ]
    )


@pytest.mark.parametrize("withheld", [False, True])
def test_each_object_value_names_the_local_object(receiver: Receiver, withheld: bool) -> None:
    connection, data, _ = receiver
    organization = _organization(ORG, "Other Instruments")
    if withheld:
        organization["fields"] = []
    records = _package(organization)
    assert _import(receiver, *records) > 0
    expected = _expected(receiver, _local(receiver, ORG))
    assert _objects(connection) == expected
    stored, journal = _rows(connection), _journal(data)
    assert _import(receiver, *records) == 0
    assert (_rows(connection), _journal(data)) == (stored, journal)
    _rebuilds_give(connection, data, stored)


def test_an_object_of_an_earlier_package_is_named_as_it_was_at_the_import(
    receiver: Receiver,
) -> None:
    connection, data, _ = receiver
    organization = _organization(ORG, "Other Instruments")
    survivor = _organization(_OTHER, "Another Maker")
    survivor["identifiers"][0]["native_id"] = "529900T8BM49AURSDO55"
    assert organization["identifiers"][0]["native_id"] == _LEI
    _import(receiver, organization, survivor)
    first, second = _local(receiver, ORG), _local(receiver, _OTHER)
    part = _made(PART, "LM358DR", ORG)
    _import(receiver, part)
    _submit(connection, Journal(data), Merge(kn_id=first, survivor=second), "duplicate")
    assert _import(receiver, part) == 0
    # A statement after the merge names the survivor.
    _import(receiver, _made(OTHER_PART, "LM358PWR", ORG, LATER), as_of=LATER)
    named = [
        (_local(receiver, PART), MANUFACTURER, first),
        (_local(receiver, OTHER_PART), MANUFACTURER, second),
    ]
    assert _objects(connection) == sorted(named)
    retired = _organization(_OTHER, "Another Maker")
    retired["identifiers"] = survivor["identifiers"]
    retired["lifecycle"]["state"] = "retired"
    _import(receiver, retired, as_of=LATER)
    # This instance still knows the object that it has retired.
    third = "kn:019b76da-a800-7000-8000-0000000000a7"
    _import(receiver, _made(third, "LM2904DR", _OTHER, LATER), as_of=LATER)
    named.append((_local(receiver, third), MANUFACTURER, second))
    assert _objects(connection) == sorted(named)
    stored = _rows(connection)["claims"]
    _rebuild(receiver, ())
    # Only a rebuild or a later load selects the facts of merged objects again, so claims compare.
    assert _rows(connection)["claims"] == stored


def _repeat(receiver: Receiver, records: tuple[dict[str, Any], ...]) -> None:
    assert _import(receiver, *records) > 0


def _rebuild(receiver: Receiver, _: tuple[dict[str, Any], ...]) -> None:
    connection, data, _ = receiver
    _settle(connection)
    rebuild(connection, data_dir=data)


@pytest.mark.parametrize("complete", [_repeat, _rebuild])
def test_an_import_that_once_failed_on_a_reference_is_completed(
    receiver: Receiver,
    monkeypatch: pytest.MonkeyPatch,
    complete: Callable[[Receiver, tuple[dict[str, Any], ...]], None],
) -> None:
    """Before references were resolved, the journal kept the versions of an import that failed."""
    connection, data, _ = receiver
    records = _package(_organization(ORG, "Other Instruments"))

    def failed(*_: Any, **__: Any) -> None:
        raise ValueError("unknown KN ID")

    with monkeypatch.context() as patched:
        patched.setattr(loader, "refresh", failed)
        with pytest.raises(ValueError, match="unknown KN ID"), connection.begin_nested():
            _import(receiver, *records)
    table = evidence_tables()["claims"]
    assert connection.scalar(sa.select(sa.func.count()).select_from(table)) == 0
    assert len(Journal(data).state().versions) > 0
    complete(receiver, records)
    assert _objects(connection) == _expected(receiver, _local(receiver, ORG))
    _rebuilds_give(connection, data, _rows(connection))
