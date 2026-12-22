"""Planted locator hazards: marker text, non-integer offsets, and documents without a key."""

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from kn.books.contract import MARKER
from kn.books.importer import import_book_package
from kn.books.locators import parse_locator
from tests.books.conftest import edit_json, refusal

type Record = dict[str, Any]
ONTOLOGY = "ontology/ontology.json"


def first_sidecar(package: Path) -> str:
    return sorted(
        path.relative_to(package).as_posix() for path in package.glob("corpus/*.citations.json")
    )[0]


def marked_sidecar(package: Path) -> tuple[str, Record, Record]:
    """A citations member, its page, and a block that declares a marker."""
    for path in sorted(package.glob("corpus/*.citations.json")):
        record = json.loads(path.read_bytes())
        for page in record["pages"]:
            block = next((item for item in page["blocks"] if item["markers"]), None)
            if block is not None:
                return path.relative_to(package).as_posix(), page, block
    raise AssertionError("the fixture declares a marker")


def test_a_block_over_a_marker_never_puts_marker_text_in_evidence(
    package_dir: Path, source: Path, tmp_path: Path
) -> None:
    member, page, block = marked_sidecar(package_dir)
    marker = block["markers"][0]
    overlap = {**block, "block_id": f"{block['block_id']}-x", "markers": []}
    overlap["char_start"] = marker["char_start"] + 1

    def plant(record: Record) -> None:
        target = next(item for item in record["pages"] if item["page"] == page["page"])
        target["blocks"].append(overlap)

    edit_json(package_dir, member, plant)
    result = import_book_package(package_dir, source, tmp_path / "data")
    rows = json.loads((Path(result["report"]).parent / "evidence.json").read_bytes())
    for row in rows:
        span = parse_locator(row["locator"])
        text = (package_dir / "corpus" / f"{span.doc_id}.md").read_text(encoding="utf-8")
        tokens = [(found.start(), found.end()) for found in MARKER.finditer(text)]
        assert not any(start < span.end and span.start < end for start, end in tokens), span


def _sidecar_offset(record: Record) -> None:
    record["pages"][0]["blocks"][1]["char_start"] += 0.5


def _sidecar_page(record: Record) -> None:
    record["pages"][0]["page"] = str(record["pages"][0]["page"])


def _evidence_offset(record: Record) -> None:
    item = next(concept for concept in record["concepts"] if concept["evidence"])["evidence"][0]
    item["char_start"] = float(item["char_start"])


def _evidence_page(record: Record) -> None:
    item = next(concept for concept in record["concepts"] if concept["evidence"])["evidence"][0]
    for locator in item["locators"]:
        if locator["kind"] == "page":
            locator["page"] = float(locator["page"])


@pytest.mark.parametrize(
    ("member", "change"),
    [
        (None, _sidecar_offset),
        (None, _sidecar_page),
        (ONTOLOGY, _evidence_offset),
        (ONTOLOGY, _evidence_page),
    ],
)
def test_a_page_or_offset_that_is_not_an_integer_is_refused(
    package_dir: Path,
    source: Path,
    tmp_path: Path,
    member: str | None,
    change: Callable[[Record], None],
) -> None:
    name = member or first_sidecar(package_dir)
    edit_json(package_dir, name, change)
    assert refusal(package_dir, source, tmp_path) == ("member_shape", name)


def test_a_document_that_is_not_named_by_its_key_is_refused(
    package_dir: Path, source: Path, tmp_path: Path
) -> None:
    old = first_sidecar(package_dir).removesuffix(".citations.json")
    new = "corpus/spaced name"
    renames = {
        f"{old}.md": f"{new}.md",
        f"{old}.citations.json": f"{new}.citations.json",
        f"{old}.md.references.json": f"{new}.md.references.json",
        f"{old}.md.metadata.json": f"{new}.md.metadata.json",
    }
    for before, after in renames.items():
        (package_dir / before).rename(package_dir / after)
    sidecar = package_dir / f"{new}.citations.json"
    record = json.loads(sidecar.read_bytes())
    record["doc_id"] = "spaced name"
    sidecar.write_text(json.dumps(record), encoding="utf-8")
    manifest = json.loads((package_dir / "manifest.json").read_bytes())
    for item in manifest["members"]:
        if item["path"] in renames:
            item["path"] = renames[item["path"]]
            data = (package_dir / item["path"]).read_bytes()
            item["sha256"], item["size_bytes"] = hashlib.sha256(data).hexdigest(), len(data)
    (package_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert refusal(package_dir, source, tmp_path) == ("document_key", f"{new}.md")


def test_a_document_without_its_citations_is_refused(
    package_dir: Path, source: Path, tmp_path: Path
) -> None:
    """Evidence that cannot be held as a page and span is refused, never imported without it."""
    sidecar = first_sidecar(package_dir)
    (package_dir / sidecar).unlink()
    manifest = json.loads((package_dir / "manifest.json").read_bytes())
    manifest["members"] = [item for item in manifest["members"] if item["path"] != sidecar]
    (package_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert refusal(package_dir, source, tmp_path) == ("missing_member", sidecar)
