"""Retention selection and recovery from backups taken before a purge."""

import json
import logging
import shutil
from datetime import timedelta
from io import BytesIO
from pathlib import Path

import pytest

from kn.archive import Archive, inputs
from kn.archive.model import ArchiveError, HttpExchange, Retention
from kn.archive.rules import RetentionPolicy
from tests.archive.fixtures import AT, LIMITS, SAMPLE, batch, capture, committed_path
from tests.archive.withdrawals import enforce, withdraw


def test_a_restore_reports_all_purged_captures_until_the_purge_is_reapplied(tmp_path: Path) -> None:
    live = Archive(tmp_path / "live")
    http = HttpExchange("GET", 200)
    original, kept = live.commit(
        batch(), [capture(http=http), capture(key="keep")], limits=LIMITS
    ).captures
    revisit = live.commit(
        batch("later"),
        [capture(http=http, revisit_of=original.record_id, fetched_at=AT + timedelta(days=1))],
        limits=LIMITS,
    ).captures[0]
    restored = Archive(tmp_path / "restore")
    shutil.copytree(live.root, restored.root)
    withdraw(live, original.record_id, purge=True)
    for directory in ("tombstones", "purges"):
        shutil.copytree(live.root / directory, restored.root / directory)

    ids = sorted([original.record_id, revisit.record_id])
    assert restored.verify()["status"] == "purge_required"
    assert restored.verify()["restored_purges"] == ids
    assert restored.reapply_purges() == ids
    assert restored.reapply_purges() == []
    assert restored.verify()["status"] == "verified"
    assert not committed_path(restored.root, batch(), original.payload_path).exists()
    assert not committed_path(restored.root, batch("later"), revisit.payload_path).exists()
    output = BytesIO()
    restored.replay(kept.fetch_id, output)
    assert output.getvalue() == SAMPLE


def test_expiry_and_reviewed_scope_apply_independently_and_are_idempotent(tmp_path: Path) -> None:
    archive = Archive(tmp_path / "archive")
    key = batch()
    entries = archive.commit(
        key,
        [
            capture(retention=Retention(access="internal", deletion_scope="delete", expires_at=AT)),
            capture(key="policy", retention=Retention(access="internal", deletion_scope="keep")),
            capture(key="future", fetched_at=AT + timedelta(days=1)),
        ],
        limits=LIMITS,
    ).captures
    policy = RetentionPolicy.model_validate(
        {"sources": {key.source_id: {"retention_days": 1}}, "purge_scopes": ("delete",)}
    )
    cutoff = AT + timedelta(days=1)
    assert set(enforce(archive, cutoff, policy)) == {
        entries[0].record_id,
        entries[1].record_id,
    }
    stones = {stone.record_id: stone for stone in archive.tombstones()}
    assert stones[entries[0].record_id].reason == "retention_expired"
    assert stones[entries[1].record_id].reason == "source_retention_ended"
    assert not committed_path(archive.root, key, entries[0].payload_path).exists()
    assert committed_path(archive.root, key, entries[1].payload_path).is_file()
    assert [item.record_id for item in archive.iter_metadata()] == [entries[2].record_id]
    files = {path: path.stat().st_mtime_ns for path in archive.root.rglob("*.json")}
    assert enforce(archive, cutoff, policy) == []
    assert {path: path.stat().st_mtime_ns for path in archive.root.rglob("*.json")} == files


def test_a_capture_that_a_stricter_redaction_refuses_can_be_withdrawn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    archive = Archive(tmp_path / "archive")
    refused, other = batch(), batch(source="other")
    uri = "https://example.test/catalog?session=abcdef"
    entry = archive.commit(refused, [capture(origin_uri=uri)], limits=LIMITS).captures[0]
    kept = archive.commit(other, [capture()], limits=LIMITS).captures[0]
    stricter = inputs._SECRET_QUERY | {"session"}
    monkeypatch.setattr(inputs, "_SECRET_QUERY", stricter)
    with pytest.raises(ArchiveError, match="capture_redaction"):
        list(archive.iter_metadata())
    assert enforce(archive, AT, None) == [], "it stops no sweep of another source"
    policy = RetentionPolicy.model_validate(
        {
            "sources": {refused.source_id: {"withdraw": True, "reason": "terms_changed"}},
            "purge_scopes": ("fixture",),
        }
    )
    assert enforce(archive, AT, policy) == [entry.record_id]
    assert not committed_path(archive.root, refused, entry.metadata_path).exists()
    assert [item.record_id for item in archive.iter_metadata()] == [kept.record_id]


def test_verify_and_reapply_report_a_partially_restored_blob(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    from kn.cli import main

    archive = Archive(tmp_path / "archive")
    monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", str(archive.root))
    caplog.set_level(logging.INFO, logger="kn.operator")
    key = batch()
    original = archive.commit(key, [capture(backend="blob")], limits=LIMITS).captures[0]
    payload = committed_path(archive.root, key, original.payload_path)
    withdraw(archive, original.record_id, purge=True)
    payload.write_bytes(SAMPLE)

    assert main(["--json", "raw", "verify"]) == 1
    assert json.loads(caplog.messages[-1])["restored_purges"] == [original.record_id]
    assert main(["raw", "verify"]) == 1
    assert original.record_id in caplog.messages[-1]
    assert main(["--json", "raw", "reapply-purges"]) == 0
    assert json.loads(caplog.messages[-1])["purged"] == [original.record_id]
    assert not payload.exists()
    assert main(["raw", "verify"]) == 0


def test_reapply_finishes_a_purge_interrupted_after_receipt_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from kn.archive import retention

    archive = Archive(tmp_path / "archive")
    entry = archive.commit(batch(), [capture()], limits=LIMITS).captures[0]

    def interrupt(*args: object) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(retention, "purge_objects", interrupt)
        with pytest.raises(KeyboardInterrupt):
            withdraw(archive, entry.record_id, purge=True)

    assert archive.verify()["restored_purges"] == [entry.record_id]
    assert archive.reapply_purges() == [entry.record_id]
    assert archive.verify()["status"] == "verified"
