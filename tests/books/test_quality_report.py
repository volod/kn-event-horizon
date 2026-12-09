"""The book's open review work is a quality result, per page, never a silent drop."""

import json
from pathlib import Path
from typing import Any

from kn.books.importer import import_book_package
from tests.books.conftest import edit_json, refusal

SUMMARY = "review/summary.json"


def test_the_quality_result_reports_open_work_per_page(
    package_dir: Path, source: Path, tmp_path: Path
) -> None:
    summary = json.loads((package_dir / SUMMARY).read_bytes())
    quality = import_book_package(package_dir, source, tmp_path / "data")["quality"]
    assert summary["pages"]
    assert quality["pages"] == summary["pages"]
    assert quality["pages_with_open_work"] == len(summary["pages"])
    assert quality["queue_entries"] == summary["queue_entries"]
    assert quality["open_markers"] == summary["markers"]
    assert quality["corpus_markers"] == sum(summary["markers"].values()) > 0
    assert quality["markers_consistent"] is True


def test_markers_reported_on_another_page_are_inconsistent(
    package_dir: Path, source: Path, tmp_path: Path
) -> None:
    def shift(record: dict[str, Any]) -> None:
        for page in record["pages"]:
            page["pdf_page"] += 1

    edit_json(package_dir, SUMMARY, shift)
    quality = import_book_package(package_dir, source, tmp_path / "data")["quality"]
    assert quality["corpus_markers"] == sum(quality["open_markers"].values())
    assert quality["markers_consistent"] is False


def test_a_malformed_page_row_is_refused(package_dir: Path, source: Path, tmp_path: Path) -> None:
    def fractional(record: dict[str, Any]) -> None:
        record["pages"][0]["queue_entries"] = 0.5

    edit_json(package_dir, SUMMARY, fractional)
    assert refusal(package_dir, source, tmp_path) == ("member_shape", SUMMARY)
