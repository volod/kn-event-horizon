"""The released scan-condition package preserves provenance without duplicate support."""

import json
from pathlib import Path

import pytest
from book_ocr.testing import scan_condition_pages as planted

from kn.books import import_book_package
from kn.books.locators import parse_locator
from kn.engine.packages.files import PackageError
from tests.books.conftest import rewrite_member


@pytest.fixture
def condition_package(tmp_path: Path) -> Path:
    return planted.write_condition_package(tmp_path / "condition", archive=False)


def test_import_reports_first_copies_and_missing_printed_pages(
    condition_package: Path, source: Path, tmp_path: Path
) -> None:
    data = tmp_path / "data"
    result = import_book_package(condition_package, source, data)
    evidence = json.loads((Path(result["report"]).parent / "evidence.json").read_bytes())
    pages = {parse_locator(row["locator"]).page for row in evidence}
    assert not pages.intersection(planted.REPEATED)

    condition = result["quality"]["scan_condition"]
    assert {row["pdf_page"]: row["first_pdf_page"] for row in condition["duplicate_pages"]} == (
        planted.REPEATED
    )
    for row in condition["duplicate_pages"]:
        assert row["evidence"]
        assert {parse_locator(locator).page for locator in row["evidence"]} == {
            row["first_pdf_page"]
        }

    gap = next(row for row in condition["defects"] if row["kind"] == "missing-pages")
    chapter = next(row for row in condition["defects"] if row["kind"] == "missing-chapter")
    assert (gap["printed_first"], gap["printed_last"]) == planted.GAP_PRINTED
    assert chapter["title"] == planted.GAP_CHAPTER
    assert chapter["printed_first"] == planted.GAP_CHAPTER_PRINTED
    repeat = import_book_package(condition_package, source, data)
    assert repeat["status"] == "not_modified"
    assert repeat["quality"] == result["quality"]


@pytest.mark.parametrize("field", ["pdf_page", "other_pdf_page"])
def test_a_defect_cannot_point_outside_the_manifest_source(
    condition_package: Path, source: Path, tmp_path: Path, field: str
) -> None:
    member = next(condition_package.glob("corpus/scan-condition-*.json"))
    condition = json.loads(member.read_bytes())
    condition["defects"][0][field] = condition["page_count"] + 1
    rewrite_member(
        condition_package,
        member.relative_to(condition_package).as_posix(),
        json.dumps(condition).encode(),
    )

    data = tmp_path / "data"
    with pytest.raises(PackageError, match="scan_condition_page"):
        import_book_package(condition_package, source, data)
    assert not data.exists()


def test_package_requires_the_scan_condition_even_if_the_manifest_drops_it(
    package_dir: Path, source: Path, tmp_path: Path
) -> None:
    manifest_path = package_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    scan = next(member for member in manifest["members"] if member["role"] == "scan-condition")
    manifest["members"].remove(scan)
    (package_dir / scan["path"]).unlink()
    manifest_path.write_text(json.dumps(manifest), encoding="ascii")

    with pytest.raises(PackageError) as error:
        import_book_package(package_dir, source, tmp_path / "data")
    assert (error.value.code, error.value.member) == ("missing_member", scan["path"])
