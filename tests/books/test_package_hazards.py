"""Planted package hazards: each is refused or classified as the book sources specification states."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from kn.books import importer, verification
from kn.books.importer import import_book_package
from tests.books.conftest import (
    edit_json,
    refusal,
    with_reviewed_label,
    write_source,
)

type Record = dict[str, Any]
ONTOLOGY = "ontology/ontology.json"
SKOS = "ontology/book.ttl"
SUMMARY = "review/summary.json"
MANIFEST = "manifest.json"
CRAFT = "space.audit.Spacecraft"


def test_metadata_that_names_another_book_is_refused(
    package_dir: Path, source: Path, tmp_path: Path
) -> None:
    member = sorted(path for path in package_dir.glob("corpus/*.metadata.json"))[0]
    name = member.relative_to(package_dir).as_posix()

    def other_book(record: Record) -> None:
        record["source_uri"] = "urn:sha256:" + "0" * 64
        record["payload_digest"] = "0" * 64

    edit_json(package_dir, name, other_book)
    assert refusal(package_dir, source, tmp_path) == ("source_mismatch", name)


def _repeat_concept(record: Record) -> None:
    record["concepts"].append(dict(record["concepts"][0]))


def _drop_markers(record: Record) -> None:
    del record["markers"]


@pytest.mark.parametrize(
    ("member", "change", "expected"),
    [
        (ONTOLOGY, _repeat_concept, ("duplicate_proposal", "")),
        (SUMMARY, _drop_markers, ("member_shape", SUMMARY)),
    ],
)
def test_the_staged_import_applies_the_run_checks(
    package_dir: Path,
    source: Path,
    tmp_path: Path,
    member: str,
    change: Callable[[Record], None],
    expected: tuple[str, str],
) -> None:
    edit_json(package_dir, member, change)
    assert refusal(package_dir, source, tmp_path) == expected


def test_the_staged_import_checks_the_expected_document_count(
    fixture_zip: Path, tmp_path: Path
) -> None:
    source = write_source(tmp_path / "source", quality__expected_volume={"min": 1, "max": 4})
    assert refusal(fixture_zip, source, tmp_path) == ("document_count", "manifest.json")


def test_a_reviewed_vocabulary_change_classifies_again(
    fixture_zip: Path, source: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = tmp_path / "data"
    first = import_book_package(fixture_zip, source, data)
    reviewed = with_reviewed_label(verification.reviewed_snapshot(), CRAFT, "Spacecraft")
    monkeypatch.setattr(verification, "reviewed_snapshot", lambda: reviewed)
    again = import_book_package(fixture_zip, source, data)
    assert again["status"] == "success"
    assert again["import_key"] != first["import_key"]
    rows = json.loads(Path(again["report"]).read_bytes())["rows"]
    craft = next(row for row in rows if row["kind"] == "concept" and row["label"] == "Spacecraft")
    assert craft["status"] == "needs_mapping"
    assert CRAFT in craft["reason"]


def test_an_importer_change_imports_again(
    fixture_zip: Path, source: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = tmp_path / "data"
    first = import_book_package(fixture_zip, source, data)
    monkeypatch.setattr(importer, "code_digest", lambda *_: "0" * 64)
    again = import_book_package(fixture_zip, source, data)
    assert again["status"] == "success"
    assert again["import_key"] != first["import_key"]


def test_a_concurrent_identical_import_is_not_modified(
    fixture_zip: Path, source: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = tmp_path / "data"
    publish = importer._publish

    def competing(destination: Path, documents: dict[str, Any]) -> bool:
        with monkeypatch.context() as inner:
            inner.setattr(importer, "_publish", publish)
            assert import_book_package(fixture_zip, source, data)["status"] == "success"
        return publish(destination, documents)

    monkeypatch.setattr(importer, "_publish", competing)
    result = import_book_package(fixture_zip, source, data)
    assert result["status"] == "not_modified"
    assert [path.name for path in (data / "book-import").rglob("*") if path.is_dir()] == [
        "space_book-example",
        result["import_key"],
    ]


@pytest.mark.parametrize(
    "field", ["language", "run_id", "captured_at", "book_ocr_version", "kn_ontology_version"]
)
def test_a_manifest_without_a_field_the_import_reads_is_refused(
    package_dir: Path, source: Path, tmp_path: Path, field: str
) -> None:
    manifest = json.loads((package_dir / MANIFEST).read_bytes())
    del manifest[field]
    (package_dir / MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")
    assert refusal(package_dir, source, tmp_path) == ("member_shape", MANIFEST)


@pytest.mark.parametrize("at", ["1969-12-31T23:59:59Z", "2149-06-07T00:00:00Z"])
def test_a_capture_time_that_no_evidence_key_can_hold_is_refused(
    package_dir: Path, source: Path, tmp_path: Path, at: str
) -> None:
    manifest = json.loads((package_dir / MANIFEST).read_bytes())
    manifest["captured_at"] = at
    (package_dir / MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")
    assert refusal(package_dir, source, tmp_path) == ("member_shape", MANIFEST)


def _long(record: Record, dataset: str, field: str) -> None:
    record[dataset][0][field] = "x" * 66_000


@pytest.mark.parametrize(
    ("member", "dataset", "field"),
    [
        (ONTOLOGY, "proposals", "proposal_id"),
        (ONTOLOGY, "concepts", "concept_id"),
        ("ontology/mappings.json", "mappings", "mapping_id"),
    ],
)
def test_a_row_id_that_no_proposal_key_can_hold_is_refused(
    package_dir: Path, source: Path, tmp_path: Path, member: str, dataset: str, field: str
) -> None:
    edit_json(package_dir, member, lambda record: _long(record, dataset, field))
    assert refusal(package_dir, source, tmp_path) == ("member_shape", member)
