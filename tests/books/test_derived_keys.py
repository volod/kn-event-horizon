"""KN derives every part, document and publication key of a package before it stages anything."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from book_ocr.contracts import keys as producer

from kn.books import import_book_package
from tests.books.conftest import (
    copy_package,
    edit_json,
    history_member,
    refusal,
    rename_document,
    replace_key,
)

type Record = dict[str, Any]
type Change = Callable[[Record], None]
# Well-formed keys of the right kinds, published by the producer for other records.
OTHER_PART = "bdoc-100797778d1188c28d2dd46a04fc9bfa"
OTHER_PUBLICATION = "bpub-102a3a7fee4985d0be0680d385255fb3"
OTHER_REVISION = "book-101ab0f39f8485cb93538a72568a4106"


def _records(package: Path) -> Record:
    record: Record = json.loads((package / history_member(package)).read_bytes())
    return record


def test_the_fixture_package_has_only_derived_keys(
    package_dir: Path, source: Path, tmp_path: Path
) -> None:
    """The producer's own functions agree, so the refusals below test the key and nothing else."""
    record = _records(package_dir)
    for part in record["parts"]:
        place = (part["segmentation_sha256"], part["node_id"], part["part_index"])
        assert producer.part_identity(record["source_sha256"], *place).text == part["document"]
    result = import_book_package(package_dir, source, tmp_path / "data")
    assert result["documents"] == len(record["current"])


def test_a_document_key_that_does_not_derive_from_its_text_is_refused(
    package_dir: Path, source: Path, tmp_path: Path
) -> None:
    """Every record, file name and digest agrees on the key; only its derivation is wrong."""
    untouched = copy_package(package_dir, tmp_path / "untouched")
    revision = _records(package_dir)["publications"][0]["revision"]
    rename_document(package_dir, revision, OTHER_REVISION)
    assert refusal(package_dir, source, tmp_path) == ("history_key", history_member(package_dir))
    # Nothing was staged, so the repaired package imports into the same directory.
    assert import_book_package(untouched, source, tmp_path / "data")["documents"] == 5


def _replace(record: Record, old: str, new: str) -> None:
    changed = json.loads(json.dumps(record).replace(old, new))
    record.clear()
    record.update(changed)


def _other_part(record: Record) -> None:
    _replace(record, record["parts"][0]["document"], OTHER_PART)


def _other_publication(record: Record) -> None:
    _replace(record, record["publications"][0]["publication"], OTHER_PUBLICATION)


def _other_history(record: Record) -> None:
    record["history_id"] = "book-ocr:another"


@pytest.mark.parametrize("change", [_other_part, _other_publication, _other_history])
def test_a_part_or_publication_key_of_another_record_is_refused(
    package_dir: Path, source: Path, tmp_path: Path, change: Change
) -> None:
    member = history_member(package_dir)
    edit_json(package_dir, member, change)
    assert refusal(package_dir, source, tmp_path) == ("history_key", member)


def _republish(package: Path, index: int) -> None:
    """Derive the publication key of one record again, so that only its inputs can be wrong."""
    record = _records(package)
    row = record["publications"][index]
    names = (row["document"], record["history_id"], row["revision"], row["previous"])
    replace_key(package, row["publication"], producer.publication_identity(*names).text)


def test_a_wrong_revision_key_under_a_derived_publication_is_refused(
    package_dir: Path, source: Path, tmp_path: Path
) -> None:
    revision = _records(package_dir)["publications"][0]["revision"]
    rename_document(package_dir, revision, OTHER_REVISION)
    _republish(package_dir, 0)
    assert refusal(package_dir, source, tmp_path) == ("history_key", history_member(package_dir))


def test_a_wrong_part_key_under_derived_later_keys_is_refused(
    package_dir: Path, source: Path, tmp_path: Path
) -> None:
    row = _records(package_dir)["publications"][0]
    replace_key(package_dir, row["document"], OTHER_PART)
    derived = producer.revision_identity(OTHER_PART, row["text_sha256"]).text
    rename_document(package_dir, row["revision"], derived)
    _republish(package_dir, 0)
    assert refusal(package_dir, source, tmp_path) == ("history_key", history_member(package_dir))


def test_a_superseded_publication_is_derived_too(
    package_dir: Path, source: Path, tmp_path: Path
) -> None:
    """An earlier publication has no document in the package, so only the history can prove it."""

    def precede(record: Record) -> None:
        row = record["publications"][0]
        earlier = {**row, "publication": OTHER_PUBLICATION}
        following = producer.publication_identity(
            row["document"], record["history_id"], row["revision"], OTHER_PUBLICATION
        ).text
        _replace(record, row["publication"], following)
        record["publications"][0]["previous"] = OTHER_PUBLICATION
        record["publications"].insert(0, earlier)

    member = history_member(package_dir)
    edit_json(package_dir, member, precede)
    assert refusal(package_dir, source, tmp_path) == ("history_key", member)
