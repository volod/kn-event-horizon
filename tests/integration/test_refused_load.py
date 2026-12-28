"""Refusals at load time must not become durable rebuild inputs."""

import json
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.engine import Connection, Engine

from kn import operations
from kn.archive import Archive
from kn.cli import main
from kn.identity.journal import Journal
from kn.identity.model import Match, Restore, Retire
from kn.interchange import importer
from kn.interchange.errors import InterchangeError
from kn.interchange.import_execution import PackageLoad, Preview, Writer
from kn.interchange.import_model import OWN_CODE, VALIDITY_CODE
from kn.interchange.import_read import open_package
from tests.integration.stated_records import part as _part
from tests.integration.stated_source import evidence_rows as _rows
from tests.integration.stated_source import instance_paths as _package_paths
from tests.integration.test_foreign_references import CONTRACT, HOST, LATER, _made
from tests.integration.test_identity_lifecycle import _submit
from tests.integration.test_interchange_import import _OTHER, _organization
from tests.integration.test_package_subjects import (
    _THIRD,
    Receiver,
    _import,
    _listed,
    _local,
    _named,
    _rebuild,
)
from tests.interchange.builders import FETCHED, ORG, OTHER_PART, PART
from tests.interchange.sealing import seal_package
from tests.interchange.supply_package import PRODUCER

REVIEW = "the package identity needs review"
CASES = [
    ("review", REVIEW),
    ("class", "keep the class of this kn identifier"),
    ("merge", REVIEW),
    ("siblings", REVIEW),
    ("restored", REVIEW),
]


@pytest.fixture
def receiver(
    seeded_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Receiver:
    return seeded_connection, _package_paths(monkeypatch, tmp_path), tmp_path


def _refusal(receiver: Receiver, reason: str) -> tuple[str, list[dict[str, Any]]]:
    maker = _organization(ORG, "Other Instruments")
    first = _part(CONTRACT, PART, "LM358DR")
    second = _part(CONTRACT, OTHER_PART, "LM358DR")
    if reason == "review":
        _import(receiver, maker, first)
        return HOST, [second]
    if reason == "restored":
        connection, data, _ = receiver
        _import(receiver, maker, producer=PRODUCER)
        journal = Journal(data)
        _submit(connection, journal, Retire(kn_id=ORG), "closed")
        _submit(connection, journal, Restore(kn_id=ORG), "opened")
        return PRODUCER, [_organization(ORG, "Other Instruments", LATER)]
    if reason == "class":
        _import(receiver, maker, producer=PRODUCER)
        return PRODUCER, [_part(CONTRACT, ORG, "LM358DR")]
    if reason == "merge":
        # A third local object already holds the shared key.
        _import(receiver, _organization(OTHER_PART, "Third Holder"), producer=PRODUCER)
        maker["lifecycle"] = {"state": "merged", "redirects": [_OTHER]}
        return PRODUCER, [_listed(maker), _organization(_OTHER, "Other Instruments")]
    assert reason == "siblings"
    return HOST, [maker, first, second]


def _durable(data: Path) -> dict[Path, bytes]:
    return {
        path: path.read_bytes()
        for root in (Archive.configured().root, data / "identity")
        for path in root.rglob("*")
        if path.is_file()
    }


@pytest.mark.parametrize(("reason", "hint"), CASES)
def test_a_load_refusal_leaves_only_its_question_and_rebuild_succeeds(
    receiver: Receiver, reason: str, hint: str
) -> None:
    connection, data, _ = receiver
    producer, records = _refusal(receiver, reason)
    before, stored = _durable(data), _rows(connection)
    events = Journal(data).state().events
    with pytest.raises(InterchangeError, match=hint):
        _import(receiver, *records, producer=producer)
    if reason == "review":
        # Only this match has a candidate here, so a person can decide it.
        *kept, asked = Journal(data).state().events
        assert kept == events
        assert isinstance(asked.payload, Match) and asked.payload.decision == "review"
        before[Journal(data).path] = Journal(data).path.read_bytes()
    assert _durable(data) == before
    _rebuild(receiver)
    assert _rows(connection) == stored
    rebuilt = Journal(data).state().events
    assert rebuilt[: len(events)] == events
    assert len(rebuilt) == len(events) + (reason == "review")


@pytest.mark.parametrize(("reason", "hint"), CASES)
def test_rebuild_reports_an_old_refusal_and_keeps_other_packages(
    receiver: Receiver,
    reason: str,
    hint: str,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection, data, _ = receiver
    producer, records = _refusal(receiver, reason)
    # Reproduce the original load after archive commit, including its partial journal.
    run = PackageLoad.run
    attempted: list[str] = []

    def without_preview(package: PackageLoad, target: Preview | Writer) -> None:
        if isinstance(target, Writer):
            attempted.append(package.record_id)
            run(package, target)

    with monkeypatch.context() as patched:
        patched.setattr(importer, "capture_code", lambda _: VALIDITY_CODE)
        patched.setattr(PackageLoad, "run", without_preview)
        with pytest.raises(InterchangeError):
            _import(receiver, *records, producer=producer)
    (capture,) = attempted
    if reason in {"merge", "siblings"}:
        assert capture.encode() in Journal(data).path.read_bytes()
    _import(receiver, _named(_THIRD, "Third Maker"))
    before, stored = _durable(data), _rows(connection)
    _rebuild(receiver)
    assert any(capture in line and hint in line for line in caplog.messages)
    assert _durable(data) == before
    assert _rows(connection) == stored


def test_database_failure_keeps_an_accepted_capture_for_retry(
    receiver: Receiver, monkeypatch: pytest.MonkeyPatch
) -> None:
    connection, data, _ = receiver
    maker = _organization(ORG, "Other Instruments")

    def unavailable(_: Connection) -> int:
        raise RuntimeError("database unavailable")

    with monkeypatch.context() as patched:
        patched.setattr(importer, "_claim_count", unavailable)
        with pytest.raises(RuntimeError, match="database unavailable"):
            _import(receiver, maker, producer=PRODUCER)
    (capture,) = Archive.configured().iter_metadata()
    assert not Journal(data).path.exists()
    assert _import(receiver, maker, producer=PRODUCER) == 1
    journal = Journal(data).path.read_bytes()
    assert capture.record_id.encode() in journal
    assert _import(receiver, maker, producer=PRODUCER) == 0
    _rebuild(receiver)
    assert Journal(data).path.read_bytes() == journal
    assert len(_rows(connection)["claims"]) == 1


def test_the_rebuild_command_names_the_skipped_package_with_diagnostics_off(
    committed_engine: Engine,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    data = _package_paths(monkeypatch, tmp_path)
    monkeypatch.setenv("KN_ENVIRONMENT", "development")
    monkeypatch.delenv("LOG_LEVEL", raising=False)
    monkeypatch.setattr(operations, "engine_from_env", lambda: committed_engine)
    monkeypatch.setattr(importer, "engine_from_env", lambda: committed_engine)
    maker = _organization(ORG, "Other Instruments")
    first = _part(CONTRACT, PART, "LM358DR")
    second = first | {"kn_id": OTHER_PART}
    payload = seal_package([maker, first, second], CONTRACT, producer=HOST, as_of=FETCHED)
    path = tmp_path / "refused.zip"
    path.write_bytes(payload)
    assert main(["--json", "interchange", "import", str(path)]) == 1
    assert json.loads(caplog.messages[-1])["error"]["hint"] == REVIEW
    assert not data.exists() and not Archive.configured().root.exists()
    capture, _, _ = importer._commit(
        payload, open_package(payload, CONTRACT), CONTRACT.digest, VALIDITY_CODE
    )
    assert main(["--json", "db", "rebuild"]) == 0
    assert json.loads(caplog.messages[-1])["refused_packages"] == [capture]
    assert main(["db", "rebuild"]) == 0
    assert capture in caplog.messages[-1]


@pytest.mark.parametrize("code", [VALIDITY_CODE, OWN_CODE])
def test_rebuild_cannot_discard_an_accepted_reference_that_it_cannot_resolve(
    receiver: Receiver, monkeypatch: pytest.MonkeyPatch, code: str
) -> None:
    connection, _, _ = receiver
    _import(receiver, _organization(ORG, "Other Instruments"))
    local = _local(receiver, ORG)
    part = _made(PART, "LM358DR", local)
    for attribute in part["identity_attributes"]:
        if attribute["field_id"] == "part.manufacturer":
            attribute["original"] = attribute["normalized"] = local
    with monkeypatch.context() as patched:
        patched.setattr(importer, "capture_code", lambda _: code)
        _import(receiver, part, producer=PRODUCER)
    stored = _rows(connection)
    assert len(stored["claims"]) == 3
    # Read as a package of another producer, its value names a record that has no object here.
    monkeypatch.setattr(importer, "own_import", lambda *_: False)
    with pytest.raises(InterchangeError, match="name an object"):
        _rebuild(receiver)
    assert _rows(connection) == stored


def test_rebuild_cannot_skip_an_interrupted_import_after_a_class_conflict(
    receiver: Receiver, monkeypatch: pytest.MonkeyPatch
) -> None:
    connection, data, _ = receiver
    maker = _organization(ORG, "Other Instruments")
    with monkeypatch.context() as patched:
        patched.delenv("KN_DATABASE_URL", raising=False)
        payload = seal_package([maker], CONTRACT, producer=PRODUCER, as_of=FETCHED)
        with pytest.raises(ValueError, match="KN_DATABASE_URL"):
            importer.import_bytes(payload, data, producer=PRODUCER)
    _import(receiver, _part(CONTRACT, ORG, "LM358DR"), producer=PRODUCER)
    stored = _rows(connection)
    with pytest.raises(InterchangeError, match="keep the class"):
        _rebuild(receiver)
    assert _rows(connection) == stored
