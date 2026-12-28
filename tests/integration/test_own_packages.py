"""A package of this instance lists objects that another source brought: each one keeps its KN ID."""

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
from kn.interchange.import_execution import Writer
from kn.interchange.importer import import_package
from kn.interchange.package_records import object_source
from tests.integration.stated_records import offer as _offer
from tests.integration.stated_records import part as _part
from tests.integration.stated_records import stock as _stock
from tests.integration.stated_source import evidence_rows as _rows
from tests.integration.stated_source import instance_paths as _package_paths
from tests.integration.test_foreign_references import CONTRACT, LATER
from tests.integration.test_identity_lifecycle import _submit
from tests.integration.test_interchange_import import _OTHER, _journal
from tests.integration.test_package_merges import _objects
from tests.integration.test_package_subjects import (
    Receiver,
    _import,
    _local,
    _named,
    _rebuild,
    _stays,
    _supplier,
)
from tests.interchange.builders import OFFER, ORG, PART, stated
from tests.interchange.supply_package import PRODUCER

NAME = "Other Instruments"
REVIEW = "the package identity needs review"


@pytest.fixture
def receiver(
    seeded_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Receiver:
    return seeded_connection, _package_paths(monkeypatch, tmp_path), tmp_path


def _own(record: dict[str, Any], kn_id: str, supplier: str | None = None) -> dict[str, Any]:
    """The record as this instance states it, under its own KN IDs."""
    attributes = [
        item | {"original": supplier, "normalized": supplier}
        if supplier is not None and item["field_id"] == "offer.supplier"
        else item
        for item in record["identity_attributes"]
    ]
    return record | {"kn_id": kn_id, "identity_attributes": attributes}


def _export(receiver: Receiver) -> Path:
    """A full export of this instance through the production reader and builder."""
    path = receiver[2] / "own.zip"
    path.write_bytes(
        build_package(
            read_snapshot(receiver[0], "internal"),
            CONTRACT,
            Audience(),
            producer_instance_id=PRODUCER,
            watermark=None,
        )
    )
    return path


def _load(receiver: Receiver, path: Path) -> int:
    with receiver[0].begin_nested():
        loaded = import_package(path, receiver[1], connection=receiver[0], producer=PRODUCER)
    assert loaded["same_producer"] is True
    return int(str(loaded["claims"]))


def _refused(receiver: Receiver, *records: dict[str, Any], match: str, asked: int = 0) -> None:
    """The refusal writes at most its questions, and a rebuild after it succeeds."""
    connection, data, folder = receiver
    archived = sorted((folder / "archive").rglob("*"))
    stored, journal = _rows(connection), _journal(data)
    with pytest.raises(InterchangeError, match=match):
        _import(receiver, *records, producer=PRODUCER)
    assert (_rows(connection), _journal(data)) == (stored, journal + asked)
    assert sorted((folder / "archive").rglob("*")) == archived
    _rebuild(receiver)
    assert _rows(connection)["claims"] == stored["claims"]


def test_a_full_export_of_two_sources_returns_to_its_instance(receiver: Receiver) -> None:
    connection, data, _ = receiver
    _import(receiver, _offer(CONTRACT), _named(ORG, NAME), _stock())
    own = _part(CONTRACT, PART, "LM358DR")
    _import(receiver, _named(_OTHER, "Another Maker"), own, producer=PRODUCER)
    before = _objects(connection)
    assert len(before) == 4
    path = _export(receiver)
    assert _load(receiver, path) > 0
    assert _objects(connection) == before
    state = Journal(data).state()
    assert all(state.link_owner(object_source(PRODUCER, key)) == key for key in before)
    stored, journal = _rows(connection), Journal(data).path.read_bytes()
    assert _load(receiver, path) == 0
    for _ in range(2):
        assert _objects(connection) == before
        assert _rows(connection)["claims"] == stored["claims"]
        assert Journal(data).path.read_bytes() == journal
        _rebuild(receiver)


@pytest.mark.parametrize("identified", [False, True])
def test_a_stated_object_of_another_source_keeps_its_kn_id(
    receiver: Receiver, identified: bool
) -> None:
    foreign = _named(ORG, NAME) if identified else _offer(CONTRACT)
    _import(receiver, *([foreign] if identified else [foreign, _supplier()]))
    before = _objects(receiver[0])
    kn_id = _local(receiver, foreign["kn_id"])
    own = _own(foreign, kn_id, None if identified else _local(receiver, ORG))
    assert _import(receiver, own, producer=PRODUCER) == len(own["fields"])
    assert _local(receiver, kn_id, PRODUCER) == kn_id
    assert _objects(receiver[0]) == before
    _stays(receiver, own, producer=PRODUCER)


def test_a_later_merge_keeps_the_claims_of_an_own_package(receiver: Receiver) -> None:
    _import(receiver, _named(ORG, NAME), _named(_OTHER, "Another Maker"))
    merged, survivor = (_local(receiver, kn_id) for kn_id in (ORG, _OTHER))
    own = _own(_named(ORG, NAME), merged)
    assert _import(receiver, own, producer=PRODUCER) == 1
    payload = Merge(kn_id=merged, survivor=survivor)
    _submit(receiver[0], Journal(receiver[1]), payload, "one-company")
    _stays(receiver, own, producer=PRODUCER)
    # An export from before the merge is left out, as for every object that is inactive here.
    later = _own(_named(ORG, "Other Instruments Ltd", LATER), merged)
    assert _import(receiver, later, producer=PRODUCER, as_of=LATER) == 0
    _stays(receiver, later, producer=PRODUCER)


@pytest.mark.parametrize("survivor_holds", [False, True])
def test_an_own_package_merges_objects_of_another_source(
    receiver: Receiver, survivor_holds: bool
) -> None:
    connection, data, _ = receiver
    names = {ORG: NAME, _OTHER: "Another Maker"}
    _import(receiver, *(_named(*item) for item in names.items()))
    survivor, merged = (_local(receiver, kn_id) for kn_id in names)
    target, source = _own(_named(ORG, NAME), survivor), _own(_named(_OTHER, names[_OTHER]), merged)
    # The other source issued the shared key, and one of the two objects holds it.
    holder, other = (target, source) if survivor_holds else (source, target)
    other["identifiers"] = other["identifiers"] + holder["identifiers"]
    source["lifecycle"] = {"redirects": [survivor], "state": "merged"}
    assert _import(receiver, target, source, producer=PRODUCER) == 2
    assert _objects(connection) == {survivor: "active", merged: "merged"}
    _stays(receiver, target, source, producer=PRODUCER)
    assert Journal(data).state().resolve(merged) == (survivor,)


def test_an_import_that_stopped_after_the_link_is_completed(
    receiver: Receiver, monkeypatch: pytest.MonkeyPatch
) -> None:
    _import(receiver, _named(ORG, NAME))
    kn_id = _local(receiver, ORG)
    own = _own(_named(ORG, NAME), kn_id)

    def stopped(*_: Any, **__: Any) -> None:
        raise RuntimeError("stopped")

    with monkeypatch.context() as patched, pytest.raises(RuntimeError, match="stopped"):
        patched.setattr(Writer, "load", stopped)
        _import(receiver, own, producer=PRODUCER)
    assert _local(receiver, kn_id, PRODUCER) == kn_id
    assert _import(receiver, own, producer=PRODUCER) == 1
    _stays(receiver, own, producer=PRODUCER)


def test_a_kn_id_of_another_class_is_refused(receiver: Receiver) -> None:
    _import(receiver, _offer(CONTRACT), _supplier())
    wrong = _own(_named(_OTHER, "Another Maker"), _local(receiver, OFFER))
    _refused(receiver, wrong, match="keep the class of this kn identifier")


def test_an_identifier_of_another_object_is_refused(receiver: Receiver) -> None:
    _import(receiver, _named(ORG, NAME), _named(_OTHER, "Another Maker"))
    own = _own(_named(ORG, NAME), _local(receiver, ORG))
    own["identifiers"] = _named(_OTHER, "Another Maker")["identifiers"]
    _refused(receiver, own, match=REVIEW, asked=1)
    # The same holds for an object that this instance has not seen. Nobody can choose it yet.
    new = _own(_named(ORG, NAME), PART)
    _refused(receiver, new, match=REVIEW)


def test_another_discriminating_attribute_still_needs_a_review(receiver: Receiver) -> None:
    _import(receiver, _part(CONTRACT, PART, "LM358DR"), _named(ORG, NAME))
    own = _own(_part(CONTRACT, PART, "LM358PWR"), _local(receiver, PART))
    for item in own["identity_attributes"]:
        if item["field_id"] == "part.manufacturer":
            item["original"] = item["normalized"] = _local(receiver, ORG)
    own["fields"] = [stated("part.mpn", "added", value="LM358PWR")]
    _refused(receiver, own, match=REVIEW, asked=1)
