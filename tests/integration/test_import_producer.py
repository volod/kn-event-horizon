"""A rebuild reads each package as its import did, whatever instance ID the environment has."""

from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.evidence.read import claims
from kn.evidence.store import evidence_tables
from kn.evidence.values import Missing
from kn.identity.journal import Journal
from kn.interchange import importer
from kn.interchange.import_model import MERGES_CODE, VALIDITY_CODE
from kn.interchange.import_producer import own_import
from kn.interchange.import_read import open_package
from tests.integration.stated_records import offer as _offer
from tests.integration.stated_records import stock as _stock
from tests.integration.stated_source import evidence_rows as _rows
from tests.integration.stated_source import instance_paths as _package_paths
from tests.integration.test_foreign_references import CONTRACT, HOST, LATER, _made
from tests.integration.test_interchange_import import _organization
from tests.integration.test_package_subjects import (
    Receiver,
    _listed,
    _local,
    _named,
    _rebuild,
    _supplier,
)
from tests.interchange.builders import FETCHED, OFFER, ORG, PART
from tests.interchange.sealing import seal_package
from tests.interchange.supply_package import PRODUCER

# After every fetch time of the supply fixtures.
EMPTIED = "2026-12-15T12:00:00Z"
# The current rule, one that archived before the check, and the last one that did not keep the producer.
CODES = [None, VALIDITY_CODE, MERGES_CODE]
IDS = ["current", "unchecked", "checked"]
OWNER_PRIVATE = {"owner_private"}


@pytest.fixture
def receiver(
    seeded_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Receiver:
    return seeded_connection, _package_paths(monkeypatch, tmp_path), tmp_path


def _load(
    receiver: Receiver,
    *records: dict[str, Any],
    producer: str,
    local: str,
    as_of: str = FETCHED,
    code: str | None = None,
) -> dict[str, object]:
    """Import a package of `producer` into the instance `local`, under an earlier rule if given."""
    connection, data, _ = receiver
    payload = seal_package(records, CONTRACT, producer=producer, as_of=as_of)
    with pytest.MonkeyPatch.context() as patched:
        if code is not None:
            patched.setattr(importer, "capture_code", lambda _: code)
        with connection.begin_nested():
            return importer.import_bytes(payload, data, connection=connection, producer=local)


def _durable(receiver: Receiver) -> tuple[dict[str, list[dict[str, object]]], bytes]:
    return _rows(receiver[0]), Journal(receiver[1]).path.read_bytes()


def _rights(connection: Connection) -> set[str]:
    return {item.evidence.rights for item in claims(connection, evidence_tables())}


def _same_under(
    receiver: Receiver,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    *instances: str,
) -> None:
    """Rebuilds under each instance ID give the same rows and journal, and refuse no package."""
    before = _durable(receiver)
    for instance in instances:
        monkeypatch.setenv("KN_INSTANCE_ID", instance)
        _rebuild(receiver)
        assert _durable(receiver) == before
    assert not [line for line in caplog.messages if "refused" in line]


@pytest.mark.parametrize("code", CODES, ids=IDS)
@pytest.mark.parametrize("local", [HOST, PRODUCER])
def test_an_import_with_the_flag_keeps_its_rights(
    receiver: Receiver,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    local: str,
    code: str | None,
) -> None:
    records = _offer(CONTRACT), _named(ORG, "Other Instruments"), _stock()
    loaded = _load(receiver, *records, producer=HOST, local=local, code=code)
    assert loaded["same_producer"] is (local == HOST)
    assert (_rights(receiver[0]) == OWNER_PRIVATE) is (local != HOST)
    _same_under(receiver, monkeypatch, caplog, PRODUCER, HOST, "renamed")


@pytest.mark.parametrize("code", CODES, ids=IDS)
def test_an_own_part_of_an_unlisted_manufacturer_survives_a_rename(
    receiver: Receiver,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    code: str | None,
) -> None:
    _load(receiver, _organization(ORG, "Other Instruments"), producer=HOST, local=PRODUCER)
    maker = _local(receiver, ORG)
    part = _made(PART, "LM358DR", maker)
    for item in part["identity_attributes"]:
        if item["field_id"] == "part.manufacturer":
            item["original"] = item["normalized"] = maker
    _load(receiver, part, producer=PRODUCER, local=PRODUCER, code=code)
    assert len(_rows(receiver[0])["claims"]) == 3
    _same_under(receiver, monkeypatch, caplog, "renamed", PRODUCER)


@pytest.mark.parametrize("code", CODES, ids=IDS)
def test_an_own_statement_of_an_identifier_of_another_source_survives_a_rename(
    receiver: Receiver,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    code: str | None,
) -> None:
    _load(receiver, _named(ORG, "Other Instruments"), producer=HOST, local=PRODUCER)
    own = _named(ORG, "Other Instruments") | {"kn_id": _local(receiver, ORG)}
    _load(receiver, own, producer=PRODUCER, local=PRODUCER, code=code)
    assert _rights(receiver[0]) > OWNER_PRIVATE
    _same_under(receiver, monkeypatch, caplog, "renamed", PRODUCER)


@pytest.mark.parametrize("code", CODES, ids=IDS)
def test_an_own_package_of_known_objects_survives_a_rename(
    receiver: Receiver,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    code: str | None,
) -> None:
    first, second = _named(ORG, "Other Instruments"), _named(ORG, "Other Instruments Ltd", LATER)
    _load(receiver, first, producer=PRODUCER, local=PRODUCER, code=code)
    # It mints and links nothing, so only the first package tells whose objects these are.
    _load(receiver, second, producer=PRODUCER, local=PRODUCER, as_of=LATER, code=code)
    assert not _rights(receiver[0]) & OWNER_PRIVATE
    _same_under(receiver, monkeypatch, caplog, "renamed", PRODUCER)


def test_the_first_import_of_a_file_decides(
    receiver: Receiver, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    record = _named(ORG, "Other Instruments")
    _load(receiver, record, producer=HOST, local=HOST)
    before = _durable(receiver)
    again = _load(receiver, record, producer=HOST, local=PRODUCER)
    assert (again["claims"], again["same_producer"]) == (0, True)
    assert _durable(receiver) == before
    assert any("first import" in line for line in caplog.messages)
    _same_under(receiver, monkeypatch, caplog, PRODUCER)


def test_a_stopped_import_is_completed_under_its_own_producer(
    receiver: Receiver, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unavailable(_: Connection) -> int:
        raise RuntimeError("database unavailable")

    record = _named(ORG, "Other Instruments")
    with monkeypatch.context() as patched:
        patched.setattr(importer, "_claim_count", unavailable)
        with pytest.raises(RuntimeError, match="database unavailable"):
            _load(receiver, record, producer=HOST, local=HOST)
    assert not Journal(receiver[1]).path.exists()
    _rebuild(receiver)
    assert len(_rows(receiver[0])["claims"]) == 1
    assert not _rights(receiver[0]) & OWNER_PRIVATE
    assert ORG in Journal(receiver[1]).state().objects


def test_a_waiting_statement_keeps_the_rights_of_its_own_import(
    receiver: Receiver, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    offer = _listed(_offer(CONTRACT))
    # The same reading at a later fetch, without its value.
    (empty,) = (item for item in _stock()["fields"] if item["field_id"] == "stock.quantity")
    del empty["value"]
    empty |= {"change": "emptied", "missing_reason": "source_empty"}
    empty["provenance"]["fetched_at"] = EMPTIED
    _load(
        receiver,
        offer,
        _supplier(),
        _listed(_stock(), empty),
        producer=HOST,
        local=HOST,
        as_of=EMPTIED,
    )
    assert not _rows(receiver[0])["claims"]
    _load(receiver, _stock(), producer=HOST, local=PRODUCER)
    stored = claims(receiver[0], evidence_tables())
    cleared = [item for item in stored if isinstance(item.value, Missing)]
    assert cleared and not {item.evidence.rights for item in cleared} & OWNER_PRIVATE
    assert all(item.kn_id == OFFER for item in stored)
    _same_under(receiver, monkeypatch, caplog, "renamed", HOST)


def test_the_environment_decides_when_the_journal_does_not_tell(receiver: Receiver) -> None:
    first, second = _named(ORG, "Other Instruments"), _named(ORG, "Other Instruments Ltd", LATER)
    _load(receiver, first, producer=HOST, local=PRODUCER, code=MERGES_CODE)
    _load(receiver, second, producer=HOST, local=PRODUCER, as_of=LATER, code=MERGES_CODE)
    payload = seal_package((second,), CONTRACT, producer=HOST, as_of=LATER)
    opened, state = open_package(payload, CONTRACT), Journal(receiver[1]).state()
    captures = sorted(Archive.configured().iter_metadata(), key=lambda item: item.fetched_at)
    given = [
        [own_import(item.code_sha256, state, opened, item.record_id, own) for own in (True, False)]
        for item in captures
    ]
    # The first package minted an object of its own here. The second one left no such event.
    assert given == [[False, False], [True, False]]
