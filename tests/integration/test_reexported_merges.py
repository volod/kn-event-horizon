"""An instance passes on a merge with its proof, and the next instance makes the same merge."""

from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.engine import Connection

from kn.evidence.ranking import Audience
from kn.identity.journal import Journal
from kn.identity.model import Merge
from kn.interchange.errors import InterchangeError
from kn.interchange.export.package import build_package
from kn.interchange.export.query import read_snapshot
from kn.interchange.import_read import open_package
from kn.interchange.importer import import_package
from tests.integration.stated_source import evidence_rows as _rows
from tests.integration.stated_source import instance_paths as _package_paths
from tests.integration.test_foreign_references import CONTRACT, HOST, LATER
from tests.integration.test_identity_lifecycle import _submit
from tests.integration.test_interchange_import import _OTHER
from tests.integration.test_package_merges import _objects
from tests.integration.test_package_subjects import (
    _THIRD,
    Receiver,
    _import,
    _local,
    _named,
    _rebuild,
)
from tests.interchange.builders import ORG, SPLIT_LEFT
from tests.interchange.supply_package import PRODUCER

NAMES = {ORG: "Alpha Instruments", _OTHER: "Beta Electronics", _THIRD: "Gamma Components"}
PRIVATE = {"authority": "authoritative", "namespace": "vendor_account", "native_id": "42"}
SECOND = "second-host"
NEXT = "next-host"
# Between the two imports, by the time that their packages state.
WATERMARK = "2026-02-01T00:00:00Z"


@pytest.fixture
def receiver(
    seeded_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Receiver:
    return seeded_connection, _package_paths(monkeypatch, tmp_path), tmp_path


def _fresh(receiver: Receiver, monkeypatch: pytest.MonkeyPatch) -> Receiver:
    """Another instance: an empty journal and archive, and a database without the first one's rows."""
    folder = receiver[2] / NEXT
    folder.mkdir()
    found = receiver[0], _package_paths(monkeypatch, folder), folder
    monkeypatch.setenv("KN_INSTANCE_ID", NEXT)
    _rebuild(found)
    assert _objects(receiver[0]) == {}
    return found


def _export(receiver: Receiver, watermark: str | None = None) -> bytes:
    return build_package(
        read_snapshot(receiver[0], "internal"),
        CONTRACT,
        Audience(),
        producer_instance_id=PRODUCER,
        watermark=watermark,
    )


def _load(receiver: Receiver, payload: bytes, local: str) -> None:
    path = receiver[2] / "relayed.zip"
    path.write_bytes(payload)
    with receiver[0].begin_nested():
        import_package(path, receiver[1], connection=receiver[0], producer=local)


def _keys(payload: bytes) -> dict[str, dict[str, str]]:
    """The authority of each identifier by its value, for each object of a package."""
    return {
        item["kn_id"]: {key["native_id"]: key["authority"] for key in item["identifiers"]}
        for item in open_package(payload, CONTRACT).records
    }


def _merged(
    receiver: Receiver, source: str, target: str, *shared: dict[str, Any], producer: str = HOST
) -> None:
    """A later package in which the producer has merged one object into the other."""
    records = [_named(key, NAMES[key], LATER) for key in (source, target)]
    for record in records:
        own = [item for item in record["identifiers"] if item not in shared]
        record["identifiers"] = [*own, *shared]
        record["fields"] = []
    records[0]["lifecycle"] = {"redirects": [target], "state": "merged"}
    _import(receiver, *records, producer=producer, as_of=LATER)


def _arrives(receiver: Receiver, payload: bytes, expected: dict[str, str]) -> None:
    """Each ID of the package names one object, also after a repeated import and a rebuild."""
    connection, data, _ = receiver
    _load(receiver, payload, NEXT)
    stored, journal = _rows(connection)["claims"], Journal(data).path.read_bytes()
    for again in (lambda: _load(receiver, payload, NEXT), lambda: _rebuild(receiver)):
        found = {key: _local(receiver, key, PRODUCER) for key in expected}
        groups = {key: found[target] for key, target in expected.items()}
        assert found == groups
        assert len(set(found.values())) == len(set(expected.values()))
        again()
        assert _rows(connection)["claims"] == stored
        assert Journal(data).path.read_bytes() == journal
    active = [key for key, state in _objects(connection).items() if state == "active"]
    assert sorted(active) == sorted(set(found.values()))


@pytest.mark.parametrize("kind", ["public", "private", "other_issuer_first", "other_issuer_last"])
@pytest.mark.parametrize("survivor_holds", [False, True])
@pytest.mark.parametrize("delta", [False, True])
def test_the_next_instance_makes_the_same_merge(
    receiver: Receiver,
    monkeypatch: pytest.MonkeyPatch,
    kind: str,
    survivor_holds: bool,
    delta: bool,
) -> None:
    records = {key: _named(key, NAMES[key]) for key in (ORG, _OTHER)}
    holder = records[ORG if survivor_holds else _OTHER]
    if kind != "public":
        holder["identifiers"].append(PRIVATE)
    shared = holder["identifiers"][-1]
    other = _named(_THIRD, NAMES[_THIRD], LATER)
    other["identifiers"].append(PRIVATE)
    if kind == "other_issuer_first":
        _import(receiver, other, producer=SECOND)
    _import(receiver, *records.values())
    if kind == "other_issuer_last":
        _import(receiver, other, producer=SECOND)
    _merged(receiver, _OTHER, ORG, shared)
    survivor = _local(receiver, ORG)
    (merged,) = [key for key, state in _objects(receiver[0]).items() if state == "merged"]
    # Rows of one transaction carry its time, so a delta of the merge starts before it.
    payload = _export(receiver, WATERMARK if delta else None)
    keys = _keys(payload)
    assert keys[survivor][shared["native_id"]] == "authoritative"
    assert keys[merged][shared["native_id"]] == "authoritative"
    # No other key moved from one record to the other.
    own = {
        records[ORG]["identifiers"][0]["native_id"],
        records[_OTHER]["identifiers"][0]["native_id"],
    }
    assert set(keys[survivor]) & set(keys[merged]) == {shared["native_id"]}
    assert (set(keys[survivor]) | set(keys[merged])) == own | {shared["native_id"]}
    expected = {survivor: survivor, merged: survivor}
    if kind.startswith("other"):
        third = _local(receiver, _THIRD, SECOND)
        if third in keys:
            assert keys[third]["42"] == "source_qualified"
            expected[third] = third
        assert (third in keys) or delta
    before = _objects(receiver[0])
    # The facts of an imported merge follow it only in a rebuild (task `identity-change-effects`).
    _rebuild(receiver)
    _load(receiver, payload, PRODUCER)
    assert _objects(receiver[0]) == before
    _arrives(_fresh(receiver, monkeypatch), payload, expected)


@pytest.mark.parametrize("later", [False, True])
def test_a_chain_of_merges_arrives(
    receiver: Receiver, monkeypatch: pytest.MonkeyPatch, later: bool
) -> None:
    """The survivor of one merge takes part in another, before or after it."""
    first, second = ((_THIRD, _OTHER), (_OTHER, ORG)) if later else ((_THIRD, ORG), (_OTHER, ORG))
    _import(receiver, *(_named(*item) for item in NAMES.items()))
    ids = {key: _local(receiver, key) for key in NAMES}
    _merged(receiver, *first, _named(_THIRD, "")["identifiers"][0])
    # The proof of the second merge is the key that the first one moved to its survivor.
    _merged(receiver, *second, _named(_THIRD, "")["identifiers"][0])
    payload = _export(receiver)
    _arrives(_fresh(receiver, monkeypatch), payload, {item: ids[ORG] for item in ids.values()})


@pytest.mark.parametrize("listed", [False, True])
def test_a_proof_that_another_object_holds_from_an_earlier_export_joins_nothing(
    receiver: Receiver, monkeypatch: pytest.MonkeyPatch, listed: bool
) -> None:
    """The first export knew one issuer of the value, so its reader registered it for that object."""
    other = _named(_THIRD, NAMES[_THIRD])
    other["identifiers"].append(PRIVATE)
    _import(receiver, other, producer=SECOND)
    earlier = _export(receiver)
    records = [_named(key, NAMES[key]) for key in (ORG, _OTHER)]
    records[1]["identifiers"].append(PRIVATE)
    _import(receiver, *records)
    _merged(receiver, _OTHER, ORG, PRIVATE)
    later = _export(receiver, None if listed else WATERMARK)
    assert (_local(receiver, _THIRD, SECOND) in _keys(later)) is listed
    following = _fresh(receiver, monkeypatch)
    _load(following, earlier, NEXT)
    before, journal = _objects(following[0]), Journal(following[1]).path.read_bytes()
    with pytest.raises(InterchangeError, match="another object here holds the private identifier"):
        _load(following, later, NEXT)
    assert _objects(following[0]) == before
    assert Journal(following[1]).path.read_bytes() == journal
    _rebuild(following)
    assert _objects(following[0]) == before


@pytest.mark.parametrize("known", [False, True])
def test_a_proof_that_a_merged_object_brought_earlier_joins_all(
    receiver: Receiver, monkeypatch: pytest.MonkeyPatch, known: bool
) -> None:
    """The reader knows the first holder of the value, and that object is part of the merge now."""
    records = [_named(key, NAMES[key]) for key in NAMES]
    records[2]["identifiers"].append(PRIVATE)
    _import(receiver, records[2])
    earlier = _export(receiver)
    _import(receiver, *records[:2])
    ids = [_local(receiver, key) for key in NAMES]
    _merged(receiver, _THIRD, ORG, records[2]["identifiers"][0])
    _merged(receiver, _OTHER, ORG, PRIVATE)
    payload = _export(receiver)
    following = _fresh(receiver, monkeypatch)
    if known:
        _load(following, earlier, NEXT)
    _arrives(following, payload, dict.fromkeys(ids, ids[0]))


def test_one_private_value_that_proves_two_merges_joins_nothing(
    receiver: Receiver, monkeypatch: pytest.MonkeyPatch
) -> None:
    fourth = _named(SPLIT_LEFT, "Delta Parts")
    fourth["identifiers"] = []
    pairs = {HOST: (ORG, _OTHER), SECOND: (_THIRD, SPLIT_LEFT)}
    monkeypatch.setitem(NAMES, SPLIT_LEFT, "Delta Parts")
    for producer, (target, source) in pairs.items():
        records = [_named(key, NAMES[key]) for key in (target, source)]
        if producer == SECOND:
            records[1]["identifiers"] = fourth["identifiers"]
        _import(receiver, *records, producer=producer)
        for record in records:
            record["identifiers"] = [*record["identifiers"], PRIVATE]
            record["fields"] = []
        records[1]["lifecycle"] = {"redirects": [target], "state": "merged"}
        _import(receiver, *records, producer=producer, as_of=LATER)
    assert sorted(_objects(receiver[0]).values()) == ["active", "active", "merged", "merged"]
    payload = _export(receiver)
    with pytest.raises(InterchangeError, match="shared authoritative identifier"):
        _load(_fresh(receiver, monkeypatch), payload, NEXT)


def test_a_reviewed_merge_without_a_proof_states_none(receiver: Receiver) -> None:
    _import(receiver, *(_named(key, NAMES[key]) for key in (ORG, _OTHER)))
    survivor, merged = (_local(receiver, key) for key in (ORG, _OTHER))
    before = {
        item.kn_id: item.identifiers for item in read_snapshot(receiver[0], "internal").objects
    }
    payload = Merge(kn_id=merged, survivor=survivor)
    _submit(receiver[0], Journal(receiver[1]), payload, "one-company")
    after = {
        item.kn_id: item.identifiers for item in read_snapshot(receiver[0], "internal").objects
    }
    assert after == before
    with pytest.raises(InterchangeError, match="shared authoritative identifier"):
        open_package(_export(receiver), CONTRACT)
