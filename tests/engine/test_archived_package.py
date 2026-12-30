"""An archive that holds an imported package: KN has no import that could replay it."""

import io
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn import operations
from kn.archive import Archive
from kn.archive.model import ArchiveError, BatchKey, Capture, Limits, Retention
from kn.cli import main
from kn.engine.replay import replay_archive
from kn.evidence.store import evidence_tables
from kn.identity.journal import Journal
from tests.engine.conftest import ProfileFile, Site
from tests.engine.test_snapshot import invoke, rows

BODY = b"PK package"
REASON = "interchange_package"


def _archived_package() -> str:
    """The capture that an import before this rule wrote, and its archive record."""
    capture = Capture(
        key="package",
        origin_uri="urn:sha256:" + "a" * 64,
        fetched_at=datetime(2026, 1, 1, tzinfo=UTC),
        body=io.BytesIO(BODY),
        config_sha256="a" * 64,
        code_sha256="b" * 64,
        retention=Retention(access="permitted", deletion_scope="interchange.package"),
        backend="blob",
        mime_type="application/zip",
    )
    batch = BatchKey(
        domain="interchange",
        source_id="interchange:package",
        run_id="a" * 64,
        batch_id="interchange",
    )
    archive = Archive.configured()
    archive.root.mkdir(parents=True, exist_ok=True)
    manifest = archive.commit(batch, (capture,), limits=Limits(len(BODY), len(BODY)))
    return manifest.captures[0].record_id


def test_a_replay_names_the_package_before_it_loads_anything(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", str(tmp_path / "archive"))
    monkeypatch.setenv("KN_RAW_INDEX_DIR", str(tmp_path / "index"))
    package = _archived_package()
    with pytest.raises(ArchiveError) as refused:
        replay_archive(cast(Connection, None), tmp_path, ())
    assert (refused.value.code, refused.value.capture) == (REASON, package)


def test_a_rebuild_with_an_archived_package_stops_and_changes_nothing(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(operations, "engine_from_env", lambda role="reader": engine)
    invoke(profile, caplog)
    claims = evidence_tables()["claims"]
    stored = rows(engine, claims, "claim_key")
    package = _archived_package()
    journal = Journal(tmp_path).path.read_bytes()
    assert stored and journal
    for _ in range(2):
        assert main(["--json", "db", "rebuild"]) == 1
        error = json.loads(caplog.messages[-1])["error"]
        assert error == {"code": "E_RAW_ARCHIVE", "reason": REASON, "capture": package}
        assert rows(engine, claims, "claim_key") == stored
        assert Journal(tmp_path).path.read_bytes() == journal
    assert main(["db", "rebuild"]) == 1
    assert package in caplog.messages[-1] and "imports no packages" in caplog.messages[-1]
