"""A stated time outside the calendar is a named archive error and changes nothing."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from kn.archive import Archive
from kn.archive.ledger import FetchLedger
from kn.archive.ledger_model import CaptureScope, LedgerRow
from kn.archive.model import ArchiveError, Retention, decode_metadata, encode
from kn.archive.sweep import RetentionPolicy
from kn.cli import main
from kn.engine.retention import read_policy
from tests.archive.fixtures import AT, LIMITS, batch, capture, committed_path
from tests.instants import LIMITS as CALENDAR_LIMITS
from tests.instants import OUTSIDE

FIRST = datetime.min.replace(tzinfo=UTC)
LAST = datetime.max.replace(tzinfo=UTC)
AT_TEXT = b"2026-01-02T03:04:05Z"
WITHDRAW_ALL = RetentionPolicy.model_validate({"sources": {"space:example": {"withdraw": True}}})


@pytest.fixture
def archive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Archive:
    monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", str(tmp_path / "archive"))
    monkeypatch.setenv("KN_RAW_INDEX_DIR", str(tmp_path / "index"))
    monkeypatch.delenv("KN_DATABASE_URL", raising=False)
    archive = Archive.configured()
    archive.commit(batch(), [capture(backend="blob")], limits=LIMITS)
    FetchLedger.configured().reindex()
    return archive


def _files(root: Path) -> dict[Path, bytes]:
    return {path: path.read_bytes() for path in root.rglob("*") if path.is_file()}


@pytest.mark.parametrize("value", OUTSIDE)
@pytest.mark.parametrize(
    ("command", "reason"),
    [
        (["enforce-retention", "--at"], "withdrawal_input"),
        (["reindex", "--since"], "index_scope"),
        (["reindex", "--before"], "index_scope"),
    ],
)
def test_raw_options_refuse_a_time_outside_the_calendar(
    archive: Archive,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    command: list[str],
    reason: str,
    value: str,
) -> None:
    before = _files(tmp_path)
    assert main(["--json", "raw", *command, value]) == 1
    error = json.loads(caplog.messages[-1])["error"]
    assert (error["code"], error["reason"]) == ("E_RAW_ARCHIVE", reason)
    assert _files(tmp_path) == before


@pytest.mark.parametrize("value", CALENDAR_LIMITS)
def test_raw_options_accept_the_first_and_last_instants(archive: Archive, value: str) -> None:
    at = datetime.fromisoformat(value)
    assert read_policy(None, value) == (at, RetentionPolicy())
    since, before = CaptureScope(since=at), CaptureScope(before=at)
    assert (since.since, before.before) == (at, at)
    ledger = FetchLedger.configured()
    assert ledger.reindex(since).covered_captures == 1
    assert ledger.reindex(before).covered_captures == 1
    withdrawn = archive.enforce_retention(at, WITHDRAW_ALL, withdrawn_at=at)
    assert len(withdrawn) == (1 if at == LAST else 0)
    assert all(stone.withdrawn_at == at for stone in archive.tombstones())


@pytest.mark.parametrize("value", OUTSIDE)
def test_the_archive_refuses_a_capture_or_withdrawal_outside_the_calendar(
    archive: Archive, tmp_path: Path, value: str
) -> None:
    at = datetime.fromisoformat(value)
    record = next(archive.iter_metadata()).record_id
    before = _files(tmp_path)
    with pytest.raises(ArchiveError, match="capture_time"):
        archive.commit(batch("002"), [capture(fetched_at=at)], limits=LIMITS)
    with pytest.raises(ArchiveError, match="withdrawal_input"):
        archive.withdraw(record, "fixture", at)
    with pytest.raises(ArchiveError, match="withdrawal_input"):
        archive.enforce_retention(at, WITHDRAW_ALL, withdrawn_at=AT)
    with pytest.raises(ArchiveError, match="withdrawal_input"):
        archive.enforce_retention(AT, WITHDRAW_ALL, withdrawn_at=at)
    with pytest.raises(ValidationError, match="outside the calendar"):
        Retention(access="internal", deletion_scope="fixture", expires_at=at)
    assert _files(tmp_path) == before


@pytest.mark.parametrize("at", [FIRST, LAST])
def test_a_capture_at_an_end_of_the_calendar_is_read_back(archive: Archive, at: datetime) -> None:
    manifest = archive.commit(batch("002"), [capture(fetched_at=at)], limits=LIMITS)
    assert archive.metadata(manifest.captures[0].record_id).fetched_at == at
    assert FetchLedger.configured().reindex().covered_captures == 2


@pytest.mark.parametrize("value", OUTSIDE)
@pytest.mark.parametrize("name", ["first_capture_at", "last_capture_at", "fetched_at"])
def test_a_manifest_outside_the_calendar_is_refused(
    archive: Archive, name: str, value: str
) -> None:
    path = committed_path(archive.root, batch(), "manifest.json")
    manifest = json.loads(path.read_bytes())
    (manifest["captures"][0] if name == "fetched_at" else manifest)[name] = value
    path.write_text(json.dumps(manifest), encoding="ascii")
    with pytest.raises(ArchiveError, match="manifest_schema"):
        archive.verify()


@pytest.mark.parametrize("value", OUTSIDE)
def test_other_archive_documents_outside_the_calendar_are_refused(
    archive: Archive, value: str
) -> None:
    metadata = next(archive.iter_metadata())
    with pytest.raises(ArchiveError, match="capture_metadata"):
        decode_metadata(encode(metadata).replace(AT_TEXT, value.encode("ascii")))
    (row,) = FetchLedger.configured().query()
    with pytest.raises(ValidationError, match="outside the calendar"):
        LedgerRow.model_validate_json(
            json.dumps({**row.model_dump(mode="json"), "fetched_at": value})
        )
    (stone,) = archive.withdraw(metadata.record_id, "fixture", AT)
    (path,) = [
        item for item in archive.root.rglob("*.json") if b"withdrawn_at" in item.read_bytes()
    ]
    path.write_bytes(encode(stone).replace(AT_TEXT, value.encode("ascii")))
    with pytest.raises(ArchiveError, match="tombstone_schema"):
        archive.verify()
