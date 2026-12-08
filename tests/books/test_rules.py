"""Locator and classification rules, and the `kn book import` command surface."""

import ast
import json
import logging
from pathlib import Path

import pytest

import kn
from kn.books.locators import Block, Document, Span, corpus_index, parse_locator
from kn.books.package import read_book_package
from kn.books.profile import book_source_profile
from kn.books.schemes import classify
from kn.cli import main

OPERATOR = "kn.operator"


def _document() -> Document:
    return Document(
        "doc.md",
        "corpus/doc.md",
        100,
        (Block("p0001-b0000", 1, 0, 40), Block("p0002-b0000", 2, 50, 100)),
        ((10, 20),),
    )


def test_evidence_splits_around_markers_and_never_covers_one() -> None:
    spans = list(_document().evidence_spans())
    assert spans == [
        Span("doc.md", 1, 0, 10),
        Span("doc.md", 1, 20, 40),
        Span("doc.md", 2, 50, 100),
    ]
    assert parse_locator(spans[1].locator()) == spans[1]
    with pytest.raises(ValueError):
        parse_locator("row=1")


@pytest.mark.parametrize(
    ("span", "block", "reason"),
    [
        (Span("doc.md", 1, 0, 10), "p0001-b0000", None),
        (Span("doc.md", 1, 5, 15), "p0001-b0000", "marker"),
        (Span("doc.md", 2, 0, 10), "p0001-b0000", "page_mismatch"),
        (Span("doc.md", 1, 35, 55), None, "outside_block"),
        (Span("doc.md", 1, 90, 120), None, "out_of_range"),
        (Span("doc.md", 2, 60, 70), "p0001-b0000", "outside_block"),
    ],
)
def test_a_cited_span_resolves_only_inside_its_block_and_page(
    span: Span, block: str | None, reason: str | None
) -> None:
    assert _document().refusal(span, block) == reason


def test_a_label_equal_to_a_reviewed_kn_concept_is_a_mapping_question(
    fixture_zip: Path, source: Path
) -> None:
    profile = book_source_profile(source)
    package = read_book_package(fixture_zip, profile.limits)
    scheme = classify(package, corpus_index(package), "space", {"spacecraft": "space.x.Craft"})
    craft = next(row for row in scheme.rows if row.kind == "concept" and row.label == "Spacecraft")
    assert craft.status == "needs_mapping"
    assert "space.x.Craft" in craft.reason
    assert not any(row.status == "accepted" for row in scheme.rows if row.kind == "mapping")


def test_the_command_reports_success_then_not_modified(
    fixture_zip: Path, source: Path, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger=OPERATOR)
    arguments = ["--json", "book", "import", str(fixture_zip), "--source", str(source)]
    arguments += ["--data-dir", str(tmp_path / "data")]
    assert main(arguments) == 0
    assert main(arguments) == 0
    results = [json.loads(record.message) for record in caplog.records if record.name == OPERATOR]
    assert [result["status"] for result in results] == ["success", "not_modified"]


def test_the_command_names_a_refused_member(
    package_dir: Path, source: Path, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger=OPERATOR)
    (package_dir / "extra.json").write_bytes(b"{}")
    arguments = ["--json", "book", "import", str(package_dir), "--source", str(source)]
    assert main([*arguments, "--data-dir", str(tmp_path / "data")]) == 1
    error = json.loads(caplog.records[-1].message)["error"]
    assert error == {"code": "E_PACKAGE", "reason": "unlisted_member", "member": "extra.json"}


def test_the_runtime_never_imports_book_ocr() -> None:
    """KN reads the package format only; recovery, OCR, and models stay in book-ocr."""
    for path in Path(kn.__file__).parent.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_bytes())):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue
            assert not any(name.partition(".")[0] == "book_ocr" for name in names), path
