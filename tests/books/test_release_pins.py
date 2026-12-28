"""The pins equal the installed book-ocr release, and every member names the manifest's book."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from book_ocr.contracts import keys
from book_ocr.knowledge_package.members import contract_digests

from kn.books import contract
from kn.keys.registry import KEY_REGISTRY_SHA256
from tests.books.conftest import edit_json, refusal

type Record = dict[str, Any]
type Change = Callable[[Record], None]
MANIFEST = "manifest.json"


def test_the_pins_equal_the_installed_release() -> None:
    assert dict(contract.PINNED_CONTRACTS) == {
        row.schema_id: (row.schema_version, row.sha256) for row in contract_digests()
    }
    assert keys.REGISTRY.digest == KEY_REGISTRY_SHA256
    for pattern, published in (
        (contract.PART_KEY, keys.PART_KEY_PATTERN),
        (contract.DOCUMENT_KEY, keys.DOCUMENT_KEY_PATTERN),
        (contract.PUBLICATION_KEY, keys.PUBLICATION_KEY_PATTERN),
    ):
        assert pattern.pattern == published


@pytest.mark.parametrize(
    "pattern",
    [
        "identity/document_identity.json",
        "corpus/*.metadata.json",
        "corpus/scan-condition-*.json",
    ],
)
def test_a_member_with_another_citation_is_refused(
    package_dir: Path, source: Path, tmp_path: Path, pattern: str
) -> None:
    member = sorted(package_dir.glob(pattern))[0].relative_to(package_dir).as_posix()

    def recite(record: Record) -> None:
        field = "citation" if "citation" in record else "document_citation"
        record[field] = "Another book."

    edit_json(package_dir, member, recite)
    assert refusal(package_dir, source, tmp_path) == ("source_mismatch", member)


def _other_source(record: Record) -> None:
    record["source_sha256"] = "0" * 64


def test_anchors_of_another_book_are_refused(
    package_dir: Path, source: Path, tmp_path: Path
) -> None:
    member = "identity/content_anchors.json"
    edit_json(package_dir, member, _other_source)
    assert refusal(package_dir, source, tmp_path) == ("source_mismatch", member)


def _older_package(record: Record) -> None:
    record["schema_version"] = "2.0.0"


def _other_registry(record: Record) -> None:
    record["key_registry_sha256"] = "0" * 64


def _no_registry(record: Record) -> None:
    del record["key_registry_sha256"]


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (_older_package, "package_version"),
        (_other_registry, "key_registry"),
        (_no_registry, "member_shape"),
    ],
)
def test_a_package_from_another_release_is_refused(
    package_dir: Path, source: Path, tmp_path: Path, change: Change, reason: str
) -> None:
    manifest = json.loads((package_dir / MANIFEST).read_bytes())
    change(manifest)
    (package_dir / MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")
    assert refusal(package_dir, source, tmp_path) == (reason, MANIFEST)
