"""One authoritative identifier from two sources gives one object, whoever states it first."""

from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.engine import Connection

from kn.identity.journal import Journal
from kn.identity.matching.ingest import Receipt, submit
from kn.identity.matching.observe import Key, Observation, Reading
from kn.identity.model import Identifier, SourceKey
from kn.identity.profiles import load_profiles
from kn.interchange import importer
from kn.interchange.errors import InterchangeError
from kn.interchange.import_model import IDENTITY_AT, NO_ISSUERS, VALIDITY_CODE
from kn.interchange.import_read import open_package
from kn.quality.project_root import discover_project_root
from tests.identity.test_matching import calibrated
from tests.integration.stated_source import instance_paths as _package_paths
from tests.integration.test_foreign_references import CONTRACT, HOST, _made
from tests.integration.test_interchange_import import _LEI, _OTHER, _journal
from tests.integration.test_own_packages import _export, _load
from tests.integration.test_package_merges import _objects
from tests.integration.test_package_subjects import (
    Receiver,
    _import,
    _local,
    _named,
    _rebuild,
    _stays,
)
from tests.interchange.builders import FETCHED, ORG, OTHER_PART, PART
from tests.interchange.sealing import seal_package
from tests.interchange.supply_package import PRODUCER
from tests.sample_keys import archive_id

SECOND = "second-host"
ORGANIZATION = "core.organization"
MPN = "LM358DR"
PRIVATE = "vendor_account"


@pytest.fixture
def receiver(
    seeded_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Receiver:
    return seeded_connection, _package_paths(monkeypatch, tmp_path), tmp_path


@pytest.fixture
def matching(monkeypatch: pytest.MonkeyPatch) -> None:
    """Profiles that link a scored match, which the shipped ones leave to a review."""
    profiles = {
        name: calibrated(item) for name, item in load_profiles(discover_project_root()).items()
    }
    monkeypatch.setattr(importer, "load_profiles", lambda _: profiles)


def _packages() -> dict[str, tuple[dict[str, Any], ...]]:
    """One organization and its part under the KN IDs and the names of two producers."""
    part = _made(OTHER_PART, MPN, _OTHER)
    for item in part["identity_attributes"]:
        if item["field_id"] == "part.manufacturer":
            item["original"] = item["normalized"] = _OTHER
    return {
        HOST: (_made(PART, MPN, ORG), _named(ORG, "Other Instruments")),
        SECOND: (part, _with_key(_OTHER, "OI Holding", "lei", _LEI)),
    }


def _with_key(kn_id: str, name: str, namespace: str, value: str) -> dict[str, Any]:
    key = {"authority": "authoritative", "namespace": namespace, "native_id": value}
    return _named(kn_id, name) | {"identifiers": [key]}


def _record(receiver: Receiver, class_id: str, *keys: Key, **values: str) -> Receipt:
    """A record of a local source, resolved as the engine resolves it."""
    connection, data, _ = receiver
    prefix = {"core.manufacturer_part": "part", ORGANIZATION: "organization"}[class_id]
    observation = Observation(
        record=SourceKey(source="fixture:local", key=class_id),
        version="1",
        observed_at=IDENTITY_AT,
        attributes=tuple(
            Reading(field_id=f"{prefix}.{name}", value=value) for name, value in values.items()
        ),
        authoritative=keys,
    )
    profile = importer.load_profiles(discover_project_root())[class_id]
    return submit(
        connection,
        Journal(data),
        profile,
        observation,
        actor="fixture",
        evidence=archive_id(class_id),
    )


def _local_source(receiver: Receiver) -> tuple[str | None, str | None]:
    """The organization and the part of a source that names the issuer of the LEI in its own way."""
    lei = Key(namespace="lei", issuer="fixture:registry", value=_LEI)
    maker = _record(receiver, ORGANIZATION, lei, name="Local Name").kn_id
    assert maker is not None
    part = _record(receiver, "core.manufacturer_part", manufacturer=maker, mpn=MPN).kn_id
    return maker, part


def _issuers(receiver: Receiver) -> list[str]:
    payloads = [item.payload for item in Journal(receiver[1]).state().events]
    return [item.issuer for item in payloads if isinstance(item, Identifier)]


def _imported_as_before(
    receiver: Receiver, monkeypatch: pytest.MonkeyPatch, *records: dict[str, Any]
) -> None:
    """An import from before this rule: its journal names the producer as the issuer."""
    with monkeypatch.context() as patched:
        patched.setattr(importer, "identifier_issuers", lambda *_, **__: NO_ISSUERS)
        _import(receiver, *records)
    assert _issuers(receiver) == [HOST]


@pytest.mark.usefixtures("matching")
@pytest.mark.parametrize("order", [(HOST, SECOND), (SECOND, HOST)])
def test_two_producers_state_one_lei(receiver: Receiver, order: tuple[str, str]) -> None:
    packages = _packages()
    for producer in order:
        assert _import(receiver, *packages[producer], producer=producer) > 0
    assert _local(receiver, ORG) == _local(receiver, _OTHER, SECOND)
    assert _local(receiver, PART) == _local(receiver, OTHER_PART, SECOND)
    assert len(_objects(receiver[0])) == 2
    assert _issuers(receiver) == ["GLEIF"]
    for producer in order:
        _stays(receiver, *packages[producer], producer=producer)


@pytest.mark.usefixtures("matching")
@pytest.mark.parametrize("local_first", [False, True])
def test_a_local_source_and_a_producer_state_one_lei(receiver: Receiver, local_first: bool) -> None:
    records = _packages()[HOST]
    if local_first:
        found = _local_source(receiver)
        _import(receiver, *records)
    else:
        _import(receiver, *records)
        found = _local_source(receiver)
    assert found == (_local(receiver, ORG), _local(receiver, PART))
    assert len(_objects(receiver[0])) == 2
    _stays(receiver, *records)


@pytest.mark.usefixtures("matching")
def test_an_earlier_journal_with_the_producer_as_the_issuer(
    receiver: Receiver, monkeypatch: pytest.MonkeyPatch
) -> None:
    packages = _packages()
    _imported_as_before(receiver, monkeypatch, *packages[HOST])
    _stays(receiver, *packages[HOST])
    _import(receiver, *packages[SECOND], producer=SECOND)
    maker, part = _local(receiver, ORG), _local(receiver, PART)
    assert (_local(receiver, _OTHER, SECOND), _local(receiver, OTHER_PART, SECOND)) == (maker, part)
    assert _local_source(receiver) == (maker, part)
    assert _issuers(receiver) == [HOST]
    for producer, records in packages.items():
        _stays(receiver, *records, producer=producer)


@pytest.mark.parametrize("order", [(HOST, SECOND), (SECOND, HOST)])
def test_a_private_value_of_two_producers_names_two_objects(
    receiver: Receiver, order: tuple[str, str]
) -> None:
    packages = {
        HOST: _with_key(ORG, "Other Instruments", PRIVATE, "42"),
        SECOND: _with_key(_OTHER, "Another Maker", PRIVATE, "42"),
    }
    for producer in order:
        assert _import(receiver, packages[producer], producer=producer) == 1
    assert _local(receiver, ORG) != _local(receiver, _OTHER, SECOND)
    assert _issuers(receiver) == list(order)
    for producer in order:
        _stays(receiver, packages[producer], producer=producer)


def test_an_export_of_two_holders_of_a_private_value_links_nothing(receiver: Receiver) -> None:
    """The contract does not carry the issuer, so the next reader could not tell the two apart."""
    _import(receiver, _with_key(ORG, "Other Instruments", PRIVATE, "42"))
    earlier = _with_key(_local(receiver, ORG), "Other Instruments", PRIVATE, "42")
    _import(receiver, earlier, producer=PRODUCER)
    # The own package states the value of its object, not a second one.
    assert _issuers(receiver) == [HOST]
    _import(receiver, _with_key(_OTHER, "Another Maker", PRIVATE, "42"), producer=SECOND)
    before = _objects(receiver[0])
    assert len(before) == 2
    # An export from before the second producer still states the value as authoritative.
    _stays(receiver, earlier, producer=PRODUCER)
    path = _export(receiver)
    _load(receiver, path)
    assert _objects(receiver[0]) == before
    journal = _journal(receiver[1])
    assert _load(receiver, path) == 0
    _rebuild(receiver)
    assert (_objects(receiver[0]), _journal(receiver[1])) == (before, journal)


@pytest.mark.parametrize("own_first", [False, True])
def test_an_own_package_keeps_its_kn_id_beside_the_private_value_of_a_producer(
    receiver: Receiver, own_first: bool
) -> None:
    packages = [
        (PRODUCER, _with_key(ORG, "Other Instruments", PRIVATE, "42")),
        (SECOND, _with_key(_OTHER, "Another Maker", PRIVATE, "42")),
    ]
    for producer, record in packages if own_first else packages[::-1]:
        assert _import(receiver, record, producer=producer) == 1
    assert _local(receiver, ORG, PRODUCER) == ORG
    assert _local(receiver, _OTHER, SECOND) not in {ORG, _OTHER}
    for producer, record in packages:
        _stays(receiver, record, producer=producer)


def test_an_own_package_with_the_lei_of_another_object_is_refused(receiver: Receiver) -> None:
    _import(receiver, _named(ORG, "Other Instruments"))
    journal = _journal(receiver[1])
    with pytest.raises(InterchangeError, match="identity needs review"):
        _import(receiver, _with_key(PART, "New", "lei", _LEI), producer=PRODUCER)
    assert _journal(receiver[1]) == journal


def test_a_rebuild_completes_a_package_that_was_refused_for_its_issuer(receiver: Receiver) -> None:
    """An earlier importer archived a package before it refused the second producer of the LEI."""
    _import(receiver, _named(ORG, "Other Instruments"))
    record = _with_key(_OTHER, "OI Holding", "lei", _LEI)
    payload = seal_package([record], CONTRACT, producer=SECOND, as_of=FETCHED)
    importer._commit(payload, open_package(payload, CONTRACT), CONTRACT.digest, VALIDITY_CODE)
    _rebuild(receiver)
    assert _local(receiver, _OTHER, SECOND) == _local(receiver, ORG)
    assert len(_objects(receiver[0])) == 1
    _stays(receiver, record, producer=SECOND)
