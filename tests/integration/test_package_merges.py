"""Import an exported redirect, keeping immutable claims under one terminal subject."""

from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts.sqlalchemy import metadata
from kn.evidence.read import claims
from kn.evidence.store import evidence_tables
from kn.identity.journal import Journal
from kn.identity.model import Merge
from kn.identity.store import contract
from kn.interchange import importer
from kn.interchange.errors import InterchangeError
from kn.interchange.export.model import ObjectSnapshot, Reading, Snapshot
from kn.interchange.export.package import build_package
from kn.interchange.import_model import VALIDITY_CODE
from kn.interchange.import_read import open_capture, open_package
from kn.interchange.importer import import_package
from tests.integration.test_foreign_references import CONTRACT, HOST, LATER
from tests.integration.test_interchange_import import _LEI, _OTHER, _package_paths
from tests.integration.test_package_corrections import _rows
from tests.integration.test_package_subjects import (
    _THIRD,
    Receiver,
    _import,
    _local,
    _named,
    _rebuild,
)
from tests.interchange.builders import ORG
from tests.interchange.supply_package import PRODUCER
from tests.interchange.test_package_export import _AUDIENCE


@pytest.fixture
def receiver(
    seeded_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Receiver:
    return seeded_connection, _package_paths(monkeypatch, tmp_path), tmp_path


def _snapshot(record: dict[str, Any], state: str) -> ObjectSnapshot:
    return ObjectSnapshot(
        kn_id=record["kn_id"],
        class_id=record["class"],
        state=state,
        redirects=(ORG,) if state == "merged" else (),
        identifiers=tuple(record["identifiers"]),
        attributes=tuple(record["identity_attributes"]),
        readings=tuple(
            Reading(**field, has_value=True, rights="CC0-1.0") for field in record["fields"]
        ),
    )


def _export(receiver: Receiver, producer: str, *objects: ObjectSnapshot) -> Path:
    path = receiver[2] / "merge.zip"
    path.write_bytes(
        build_package(
            Snapshot(LATER, objects),
            CONTRACT,
            _AUDIENCE,
            producer_instance_id=producer,
            watermark=None,
        )
    )
    return path


def _objects(connection: Connection) -> dict[str, str]:
    table = metadata(contract()).tables["identity.objects"]
    return dict(connection.execute(sa.select(table.c.kn_id, table.c.state)).all())


def _check(receiver: Receiver, path: Path, expected: dict[str, str]) -> None:
    connection, data, _ = receiver
    stored = _rows(connection)["claims"]
    journal = Journal(data).path.read_bytes()
    assert _objects(connection) == expected
    assert import_package(path, data, connection=connection, producer=PRODUCER)["claims"] == 0
    assert Journal(data).path.read_bytes() == journal
    _rebuild(receiver)
    assert _objects(connection) == expected
    assert _rows(connection)["claims"] == stored
    assert Journal(data).path.read_bytes() == journal


@pytest.mark.parametrize("producer", [HOST, PRODUCER])
@pytest.mark.parametrize("known", [False, True])
def test_exported_merge(receiver: Receiver, producer: str, known: bool) -> None:
    connection, data, _ = receiver
    target = _named(ORG, "Alpha Instruments")
    source = _named(_OTHER, "Beta Electronics")
    if known:
        assert _import(receiver, target, source, producer=producer) == 2
        original = [_local(receiver, key, producer) for key in (ORG, _OTHER)]
    # Only the survivor registered the shared key before the package arrived.
    source["identifiers"] += target["identifiers"]
    path = _export(receiver, producer, _snapshot(target, "active"), _snapshot(source, "merged"))
    result = import_package(path, data, connection=connection, producer=PRODUCER)
    assert result["claims"] == (0 if known else 2)
    state = Journal(data).state()
    (active,) = [item.kn_id for item in state.objects.values() if item.state == "active"]
    expected = {active: "active"}
    if known or producer == PRODUCER:
        survivor, merged = original if known else (ORG, _OTHER)
        assert active == survivor
        assert state.resolve(merged) == (active,)
        expected[merged] = "merged"
    if producer == PRODUCER:
        assert expected == {ORG: "active", _OTHER: "merged"}
    else:
        assert set(expected).isdisjoint({ORG, _OTHER})
    stored = claims(connection, evidence_tables())
    assert {item.value.text for item in stored} == {"Alpha Instruments", "Beta Electronics"}
    assert all(state.resolve(item.kn_id) == (active,) for item in stored)
    (held,) = state.identifiers("lei", _LEI)
    assert held.kn_id == active
    _check(receiver, path, expected)


@pytest.mark.parametrize("producer", [HOST, PRODUCER])
def test_merge_before_retirement_without_fields(receiver: Receiver, producer: str) -> None:
    connection, data, _ = receiver
    target = _named(ORG, "Alpha Instruments")
    sources = [_named(_OTHER, "Beta Electronics"), _named(_THIRD, "Gamma Components")]
    assert _import(receiver, target, *sources, producer=producer) == 3
    survivor, *merged = [_local(receiver, item["kn_id"], producer) for item in [target, *sources]]
    # The identifiers on the two merged objects now also appear on the survivor.
    for source in sources:
        target["identifiers"] += source["identifiers"]
        source["fields"] = []
    target["fields"] = []
    path = _export(
        receiver,
        producer,
        _snapshot(target, "retired"),
        *(_snapshot(item, "merged") for item in sources),
    )
    assert import_package(path, data, connection=connection, producer=PRODUCER)["claims"] == 0
    state = Journal(data).state()
    assert all(state.resolve(item) == (survivor,) for item in merged)
    events = [event.payload for event in state.events if isinstance(event.payload, Merge)]
    assert {item.kn_id for item in events} == set(merged)
    assert all(item.authoritative.kn_id == survivor for item in events)
    _check(receiver, path, {survivor: "retired", **dict.fromkeys(merged, "merged")})


@pytest.mark.parametrize("producer", [HOST, PRODUCER])
def test_new_shared_identifier_without_deliveries(receiver: Receiver, producer: str) -> None:
    connection, data, _ = receiver
    target = _named(ORG, "Alpha Instruments")
    source = _named(_OTHER, "Beta Electronics")
    _import(receiver, target, source, producer=producer)
    survivor, merged = [_local(receiver, key, producer) for key in (ORG, _OTHER)]
    key = _named(_THIRD, "Gamma Components")["identifiers"][0]
    for item in [target, source]:
        item["identifiers"].append(key)
        item["fields"] = []
    path = _export(receiver, producer, _snapshot(target, "active"), _snapshot(source, "merged"))
    assert import_package(path, data, connection=connection, producer=PRODUCER)["claims"] == 0
    state = Journal(data).state()
    (held,) = state.identifiers("lei", key["native_id"])
    assert held.kn_id == survivor
    assert state.resolve(merged) == (survivor,)
    _check(receiver, path, {survivor: "active", merged: "merged"})


def test_shared_key_reaches_the_survivor_before_another_redirect(receiver: Receiver) -> None:
    target = _named(ORG, "Alpha Instruments")
    first = _named(_OTHER, "Beta Electronics")
    holder = _named(_THIRD, "Gamma Components")
    _import(receiver, target, first, holder, producer=PRODUCER)
    for item in [first, target]:
        item["identifiers"] += holder["identifiers"]
    path = _export(
        receiver,
        PRODUCER,
        _snapshot(target, "active"),
        _snapshot(first, "merged"),
        _snapshot(holder, "merged"),
    )
    import_package(path, receiver[1], connection=receiver[0], producer=PRODUCER)
    _check(receiver, path, {ORG: "active", _OTHER: "merged", _THIRD: "merged"})


def test_intermediate_survivor(receiver: Receiver) -> None:
    target = _named(ORG, "Alpha Instruments")
    middle = _named(_OTHER, "Beta Electronics")
    source = _named(_THIRD, "Gamma Components")
    source["identifiers"] += middle["identifiers"]
    middle["identifiers"] += target["identifiers"]
    source["lifecycle"] = {"state": "merged", "redirects": [_OTHER]}
    middle["lifecycle"] = {"state": "merged", "redirects": [ORG]}
    assert _import(receiver, target, middle, source, producer=PRODUCER) == 3
    state = Journal(receiver[1]).state()
    assert state.resolve(_THIRD) == state.resolve(_OTHER) == (ORG,)
    _check(
        receiver, receiver[2] / "package.zip", {ORG: "active", _OTHER: "merged", _THIRD: "merged"}
    )


def test_earlier_single_owner_capture_keeps_its_claims(
    receiver: Receiver, monkeypatch: pytest.MonkeyPatch
) -> None:
    connection, data, _ = receiver
    target = _named(ORG, "Alpha Instruments")
    source = _named(_OTHER, "Beta Electronics")
    source["identifiers"] = target["identifiers"]
    source["identifiers"][0]["valid_to"] = LATER
    path = _export(receiver, HOST, _snapshot(target, "active"), _snapshot(source, "merged"))
    # The earlier reader checked equality alone. Matching linked both to one object.
    with monkeypatch.context() as patched:
        patched.setattr(importer, "CAPTURE_CODE", VALIDITY_CODE)
        patched.setattr(
            importer,
            "open_package",
            lambda payload, contract: open_capture(payload, contract, VALIDITY_CODE),
        )
        assert import_package(path, data, connection=connection, producer=PRODUCER)["claims"] == 2
    stored = _rows(connection)["claims"]
    before = Journal(data).path.read_bytes()
    with pytest.raises(InterchangeError, match="shared authoritative identifier"):
        import_package(path, data, connection=connection, producer=PRODUCER)
    _rebuild(receiver)
    assert _rows(connection)["claims"] == stored
    assert Journal(data).path.read_bytes() == before


def test_valid_merge_archived_before_the_load_completes(
    receiver: Receiver, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = _named(ORG, "Alpha Instruments")
    source = _named(_OTHER, "Beta Electronics")
    source["identifiers"] += target["identifiers"]
    path = _export(receiver, PRODUCER, _snapshot(target, "active"), _snapshot(source, "merged"))
    payload = path.read_bytes()
    with monkeypatch.context() as patched:
        patched.setattr(importer, "CAPTURE_CODE", VALIDITY_CODE)
        importer._commit(payload, open_package(payload, CONTRACT), CONTRACT.digest)
    _rebuild(receiver)
    assert len(_rows(receiver[0])["claims"]) == 2
    _check(receiver, path, {ORG: "active", _OTHER: "merged"})
