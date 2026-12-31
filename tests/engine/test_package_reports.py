"""The engine keeps the report of a package load in one directory for each capture."""

from pathlib import Path
from types import SimpleNamespace
from typing import cast

from kn.archive import Archive
from kn.archive.model import BatchKey
from kn.engine.packages.bundle import PACKAGE_BATCH
from kn.engine.packages.reports import REPORT_FILE, publish_report, remove_withdrawn_reports


def _batch(run: str, name: str = PACKAGE_BATCH) -> BatchKey:
    return BatchKey(domain="space", source_id="space:book", run_id=run, batch_id=name)


def _archive(*withdrawn: BatchKey) -> Archive:
    stones = [SimpleNamespace(batch=batch) for batch in withdrawn]
    return cast(Archive, SimpleNamespace(tombstones=lambda: stones))


def test_a_withdrawal_removes_only_the_directory_of_its_capture(tmp_path: Path) -> None:
    gone, kept = (publish_report(tmp_path, _batch(run), {"text": run}) for run in ("one", "two"))
    assert gone.name == kept.name == REPORT_FILE
    assert publish_report(tmp_path, _batch("two"), {"text": "two"}) == kept
    assert [path.name for path in kept.parent.iterdir()] == [REPORT_FILE]
    (gone.parent / "tmp-stopped").write_text("text of a load that was killed", encoding="ascii")
    # A batch of another kind, and a capture that never had a report.
    archive = _archive(_batch("one"), _batch("two", "http"), _batch("three"))
    for _ in range(2):
        remove_withdrawn_reports(tmp_path, archive)
        assert [path for path in tmp_path.rglob("*") if path.is_file()] == [kept]
