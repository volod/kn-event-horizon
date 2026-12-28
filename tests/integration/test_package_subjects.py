"""The subject of an observation in a package: known, listed, absent or changed since the import."""

from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.engine import Connection

from kn.db.rebuild import rebuild
from kn.evidence.read import claims
from kn.evidence.store import evidence_tables
from kn.identity.journal import Journal
from kn.identity.lifecycle_reviews import Reclassification
from kn.identity.model import Assignment, Link, Retire, SourceKey, Split
from kn.interchange import importer
from kn.interchange.errors import InterchangeError
from kn.interchange.import_model import VALIDITY_CODE
from kn.interchange.import_read import open_package
from kn.interchange.importer import import_package
from kn.interchange.package_records import object_source
from tests.integration.stated_records import offer as _offer
from tests.integration.stated_records import parameter as _parameter
from tests.integration.stated_records import part as _part
from tests.integration.stated_records import price as _price
from tests.integration.stated_records import stock as _stock
from tests.integration.stated_records import substitute as _substitute
from tests.integration.stated_source import evidence_rows as _rows
from tests.integration.stated_source import instance_paths as _package_paths
from tests.integration.stated_source import settle as _settle
from tests.integration.test_foreign_references import CONTRACT, HOST, LATER
from tests.integration.test_identity_lifecycle import _submit
from tests.integration.test_interchange_import import _OTHER, _journal, _organization
from tests.interchange.builders import FETCHED, OFFER, ORG, OTHER_PART, PART, emptied
from tests.interchange.sealing import seal_package
from tests.interchange.supply_package import PRODUCER

_THIRD = "kn:019b76da-a800-7000-8000-0000000000b7"
_LEIS = {_OTHER: "529900T8BM49AURSDO55", _THIRD: "213800D1EI4B9WTWWD28"}
STOCK = ["stock.kind", "stock.observed_at", "stock.quantity"]

type Receiver = tuple[Connection, Path, Path]


@pytest.fixture
def receiver(
    seeded_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Receiver:
    return seeded_connection, _package_paths(monkeypatch, tmp_path), tmp_path


def _import(
    receiver: Receiver, *records: dict[str, Any], producer: str = HOST, as_of: str = FETCHED
) -> int:
    connection, data, folder = receiver
    path = folder / "package.zip"
    path.write_bytes(seal_package(records, CONTRACT, producer=producer, as_of=as_of))
    with connection.begin_nested():
        imported = import_package(path, data, connection=connection, producer=PRODUCER)
    return int(str(imported["claims"]))


def _rebuild(receiver: Receiver) -> None:
    connection, data, _ = receiver
    _settle(connection)
    with connection.begin_nested():
        rebuild(connection, data_dir=data)


def _local(receiver: Receiver, kn_id: str, producer: str = HOST) -> str:
    found = Journal(receiver[1]).state().link_owner(object_source(producer, kn_id))
    assert found is not None
    return found


def _fields(connection: Connection, kn_id: str) -> list[str]:
    """The fields that the claims of an object state."""
    stored = claims(connection, evidence_tables())
    return sorted(item.field_id for item in stored if item.kn_id == kn_id)


def _stays(receiver: Receiver, *records: dict[str, Any], producer: str = HOST) -> None:
    """A repeated import adds nothing, and rebuilds give the same claims from the same journal."""
    connection, data, _ = receiver
    stored, journal = _rows(connection)["claims"], _journal(data)
    assert _import(receiver, *records, producer=producer) == 0
    for _ in range(2):
        assert (_rows(connection)["claims"], _journal(data)) == (stored, journal)
        _rebuild(receiver)
    assert (_rows(connection)["claims"], _journal(data)) == (stored, journal)


def _listed(record: dict[str, Any], *fields: dict[str, Any]) -> dict[str, Any]:
    return {**record, "fields": list(fields)}


def _named(kn_id: str, name: str, at: str = FETCHED) -> dict[str, Any]:
    record = _organization(kn_id, name, at)
    if kn_id in _LEIS:
        record["identifiers"][0]["native_id"] = _LEIS[kn_id]
    return record


def _supplier() -> dict[str, Any]:
    """The organization that the identity attributes of the offer and the part name."""
    return _listed(_named(ORG, "Other Instruments"))


def _about(kn_id: str) -> dict[str, Any]:
    return _parameter() | {"subject_kn_id": kn_id, "subject_class": "core.organization"}


@pytest.mark.parametrize("producer", [HOST, PRODUCER])
@pytest.mark.parametrize("fields", [(), (emptied("offer.sku"),)])
def test_a_listed_subject_without_a_value_is_enough(
    receiver: Receiver, producer: str, fields: tuple[dict[str, Any], ...]
) -> None:
    relation = _substitute(OTHER_PART, "drop_in", "manufacturer")
    # The kind alone: no value of the relation names its source.
    relation["fields"] = [item for item in relation["fields"] if item["field_id"][-4:] == "kind"]
    records = (
        _listed(_offer(CONTRACT), *fields),
        _stock(),
        _listed(_part(CONTRACT, PART, "LM358DR")),
        relation,
        _supplier(),
    )
    assert _import(receiver, *records, producer=producer) == len(STOCK) + 1
    state = Journal(receiver[1]).state()
    offer, part = (
        state.link_owner(object_source(producer, kn_id)) or kn_id for kn_id in (OFFER, PART)
    )
    assert (offer == OFFER) is (producer == PRODUCER)
    assert _fields(receiver[0], offer) == STOCK
    assert _fields(receiver[0], part) == ["substitute.kind"]
    _stays(receiver, *records, producer=producer)


@pytest.mark.parametrize("producer", [HOST, PRODUCER])
def test_a_refused_package_stops_no_rebuild(receiver: Receiver, producer: str) -> None:
    connection, data, _ = receiver
    with pytest.raises(InterchangeError):
        _import(receiver, _stock(), producer=producer)
    assert _journal(data) == 0
    _rebuild(receiver)
    assert _rows(connection)["claims"] == []
    _import(receiver, _offer(CONTRACT), _supplier(), producer=producer)
    # The offer is known now, so the same package is accepted.
    assert _import(receiver, _stock(), producer=producer) == len(STOCK)
    _stays(receiver, _stock(), producer=producer)


@pytest.mark.parametrize("listed", [False, True])
def test_an_own_package_observes_an_object_that_another_source_brought(
    receiver: Receiver, monkeypatch: pytest.MonkeyPatch, listed: bool
) -> None:
    _import(receiver, _offer(CONTRACT), _supplier())
    offer = _local(receiver, OFFER)
    stock = _stock() | {"subject_kn_id": offer}
    own = _listed(_offer(CONTRACT)) | {"kn_id": offer}
    # A package of this instance names its own supplier, which it need not list.
    for item in own["identity_attributes"]:
        if item["field_id"] == "offer.supplier":
            item["original"] = item["normalized"] = _local(receiver, ORG)
    records = [own, stock] if listed else [stock]
    assert _import(receiver, *records, producer=PRODUCER) == len(STOCK)
    assert _fields(receiver[0], offer) == ["offer.sku", *STOCK]
    # The offer and its supplier.
    assert len(Journal(receiver[1]).state().objects) == 2
    _stays(receiver, *records, producer=PRODUCER)
    # A replay reads the instance ID from the environment, and it can differ from the import.
    monkeypatch.setenv("KN_INSTANCE_ID", "renamed")
    _rebuild(receiver)
    assert _fields(receiver[0], offer) == ["offer.sku", *STOCK]


@pytest.mark.parametrize("repeat", [False, True])
def test_the_subject_completes_a_package_that_an_earlier_version_archived(
    receiver: Receiver,
    caplog: pytest.LogCaptureFixture,
    repeat: bool,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = seal_package((_stock(),), CONTRACT, producer=HOST, as_of=FETCHED)
    capture, _, _ = importer._commit(
        payload, open_package(payload, CONTRACT), CONTRACT.digest, VALIDITY_CODE
    )
    _rebuild(receiver)
    assert any(capture in line for line in caplog.messages)
    _import(receiver, _offer(CONTRACT), _supplier())
    if repeat:
        assert _import(receiver, _stock()) == len(STOCK)
    else:
        _rebuild(receiver)
    assert _fields(receiver[0], _local(receiver, OFFER)) == ["offer.sku", *STOCK]
    _stays(receiver, _stock())


def test_a_subject_that_was_retired_here_stops_no_rebuild(receiver: Receiver) -> None:
    connection, data, _ = receiver
    _import(receiver, _named(ORG, "Other Instruments"))
    # Another ID of the producer for the same organization: its record is linked and mints nothing.
    second = _organization(_OTHER, "Other Instruments", LATER)
    _import(receiver, second, _about(_OTHER), as_of=LATER)
    organization = _local(receiver, _OTHER)
    assert organization == _local(receiver, ORG)
    _submit(connection, Journal(data), Retire(kn_id=organization), "closed")
    _stays(receiver, _about(_OTHER))
    # A new statement about a retired object is left out, as for an object that its record minted.
    later = _about(_OTHER)
    later["fields"][1]["value"] = "5.0"
    assert _import(receiver, later, as_of=LATER) == 0
    _stays(receiver, later)


def test_an_object_is_not_merged_into_one_that_was_retired_here(receiver: Receiver) -> None:
    connection, data, _ = receiver
    first, other = _named(ORG, "Other Instruments"), _named(_OTHER, "Another Maker")
    again = _named(_THIRD, "Another Maker", LATER) | {"identifiers": other["identifiers"]}
    _import(receiver, first, other)
    _import(receiver, again, as_of=LATER)
    survivor = _local(receiver, _THIRD)
    assert survivor == _local(receiver, _OTHER)
    _submit(connection, Journal(data), Retire(kn_id=survivor), "closed")
    merged = _listed(first) | {
        "identifiers": first["identifiers"] + other["identifiers"],
        "lifecycle": {"redirects": [_THIRD], "state": "merged"},
    }
    _stays(receiver, merged, _listed(again))
    assert Journal(data).state().objects[_local(receiver, ORG)].state == "active"


def test_an_observation_stays_where_a_split_put_it(receiver: Receiver) -> None:
    connection, data, _ = receiver
    names = {ORG: "Other Instruments", _OTHER: "Another Maker", _THIRD: "Third Maker"}
    records = [*(_named(*item) for item in names.items()), _about(ORG)]
    _import(receiver, *records)
    whole, left, right = (_local(receiver, kn_id) for kn_id in names)
    parts = tuple(
        Assignment(item_id=key, successor=right if _observes(item.event.payload) else left)
        for key, item in Journal(data).state().owned(whole).items()
    )
    split = Split(kn_id=whole, successors=(left, right), assignments=parts)
    _submit(connection, Journal(data), split, "two-companies")
    assert _local(receiver, ORG) == left
    _stays(receiver, *records)


def test_a_subject_of_another_class_is_refused_and_an_earlier_observation_stays(
    receiver: Receiver,
) -> None:
    connection, data, _ = receiver
    _import(receiver, _offer(CONTRACT), _supplier())
    _import(receiver, _stock())
    stored, journal = _rows(connection), _journal(data)
    wrong = _parameter() | {"subject_kn_id": OFFER}
    with pytest.raises(InterchangeError, match="use the class of the object"):
        _import(receiver, wrong)
    assert (_rows(connection), _journal(data)) == (stored, journal)
    offer = _local(receiver, OFFER)
    part = Reclassification(
        kn_id=offer,
        entity_class="core.manufacturer_part",
        anchor=SourceKey(source="review", key="offer-is-a-part"),
    )
    _submit(connection, Journal(data), part, "a-part")
    _stays(receiver, _stock())
    price = _price(1, "0.42")
    with pytest.raises(InterchangeError, match="use the class of the object"):
        _import(receiver, price)
    _rebuild(receiver)


def _observes(payload: object) -> bool:
    return isinstance(payload, Link) and payload.record.key.startswith("pkgrecord")


@pytest.mark.parametrize("retired", [False, True])
def test_a_subject_that_the_producer_merged_is_one_object_here(
    receiver: Receiver, retired: bool
) -> None:
    merged = _listed(_organization(ORG, "Other Instruments"))
    merged["lifecycle"] = {"redirects": [_OTHER], "state": "merged"}
    survivor = _organization(_OTHER, "Other Instruments")
    if retired:
        survivor["lifecycle"]["state"] = "retired"
    records = (merged, survivor, _about(ORG))
    assert _import(receiver, *records) == 1 + len(_about(ORG)["fields"])
    (item,) = Journal(receiver[1]).state().objects.values()
    assert item.state == ("retired" if retired else "active")
    assert len(_fields(receiver[0], item.kn_id)) == 1 + len(_about(ORG)["fields"])
    _stays(receiver, *records)
