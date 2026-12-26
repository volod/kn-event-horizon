"""The publication history is sound, and the corpus is exactly its current documents."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from book_ocr.contracts import keys

from kn.books import import_book_package
from tests.books.conftest import edit_json, history_member, refusal, replace_key, rewrite_member

type Record = dict[str, Any]
type Change = Callable[[Record], None]
MANIFEST = "manifest.json"
OTHER_PART = "bdoc-100797778d1188c28d2dd46a04fc9bfa"
OTHER_PUBLICATION = "bpub-102a3a7fee4985d0be0680d385255fb3"


def test_evidence_and_the_report_name_current_documents(
    package_dir: Path, source: Path, tmp_path: Path
) -> None:
    history = json.loads((package_dir / history_member(package_dir)).read_bytes())
    result = import_book_package(package_dir, source, tmp_path / "data")
    assert result["package"]["publication_history"] == {
        "history_id": "book-ocr:main",
        "segmentation_sha256": history["segmentation_sha256"],
        "publications": 5,
        "current": 5,
    }
    evidence = json.loads((Path(result["report"]).parent / "evidence.json").read_bytes())
    cited = {row["locator"].rpartition("doc=")[2] for row in evidence}
    assert cited == {row["revision"] for row in history["publications"]}


def _republish(package: Path) -> None:
    """Give the first document an earlier publication with another text, as its writer would."""
    history = json.loads((package / history_member(package)).read_bytes())
    row, name = history["publications"][0], history["history_id"]
    part = row["document"]
    revision = keys.revision_identity(part, "3" * 64).text
    first = keys.publication_identity(part, name, revision, None).text
    later = keys.publication_identity(part, name, row["revision"], first).text
    replace_key(package, row["publication"], later)

    def precede(record: Record) -> None:
        earlier = {**record["publications"][0], "publication": first, "revision": revision}
        record["publications"][0]["previous"] = first
        record["publications"].insert(0, {**earlier, "text_sha256": "3" * 64})

    edit_json(package, history_member(package), precede)
    document = f"corpus/{row['revision']}.md.metadata.json"
    edit_json(package, document, lambda record: record.update(previous_publication=first))


def test_a_republished_document_keeps_its_predecessor(
    package_dir: Path, source: Path, tmp_path: Path
) -> None:
    _republish(package_dir)
    result = import_book_package(package_dir, source, tmp_path / "data")
    history = result["package"]["publication_history"]
    assert (result["documents"], history["publications"], history["current"]) == (5, 6, 5)


def _other_source(record: Record) -> None:
    record["source_sha256"] = "0" * 64


def _legacy_revision(record: Record) -> None:
    record["publications"][0]["revision"] = "book-0123456789abcdef-0123456789abcdef.md"


def _wrong_kind(record: Record) -> None:
    record["publications"][0]["revision"] = record["publications"][0]["document"]


def _unknown_predecessor(record: Record) -> None:
    record["publications"][0]["previous"] = OTHER_PUBLICATION


def _foreign_predecessor(record: Record) -> None:
    first, second = record["publications"][:2]
    second["previous"] = first["publication"]


def _second_root(record: Record) -> None:
    row = {**record["publications"][0], "publication": OTHER_PUBLICATION}
    record["publications"].append(row)


def _fork(record: Record) -> None:
    row = record["publications"][0]
    for key in (OTHER_PUBLICATION, "bpub-1026a39938458788bc7909d5915ac159"):
        fork = {**row, "publication": key, "previous": row["publication"]}
        record["publications"].append(fork)


def _repeated_publication(record: Record) -> None:
    row = record["publications"][0]
    record["publications"].append({**row, "previous": row["publication"]})


def _unpublished_part(record: Record) -> None:
    record["parts"].append({**record["parts"][0], "document": OTHER_PART})


def _misplaced_part(record: Record) -> None:
    record["parts"][0]["part_index"] = 7


def _self_continuity(record: Record) -> None:
    part = record["parts"][0]["document"]
    row = {"document": part, "continues": part, "relation": "same-blocks"}
    record["continuity"].append(row)


def _superseded_current(record: Record) -> None:
    row = record["publications"][0]
    later = {**row, "publication": OTHER_PUBLICATION, "previous": row["publication"]}
    record["publications"].append(later)


def _repeated_current(record: Record) -> None:
    record["current"].append(record["current"][0])


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (_other_source, "history_source"),
        (_legacy_revision, "member_shape"),
        (_wrong_kind, "member_shape"),
        (_unknown_predecessor, "history_chain"),
        (_foreign_predecessor, "history_chain"),
        (_second_root, "history_chain"),
        (_fork, "history_chain"),
        (_repeated_publication, "history_chain"),
        (_unpublished_part, "history_chain"),
        (_self_continuity, "history_chain"),
        (_superseded_current, "history_current"),
        (_repeated_current, "history_current"),
    ],
)
def test_an_unsound_history_is_refused(
    package_dir: Path, source: Path, tmp_path: Path, change: Change, reason: str
) -> None:
    member = history_member(package_dir)
    edit_json(package_dir, member, change)
    assert refusal(package_dir, source, tmp_path) == (reason, member)


def test_a_part_outside_its_segmentation_is_refused(
    package_dir: Path, source: Path, tmp_path: Path
) -> None:
    edit_json(package_dir, history_member(package_dir), _misplaced_part)
    segmentation = next(package_dir.glob("corpus/segmentation-*.json"))
    member = segmentation.relative_to(package_dir).as_posix()
    assert refusal(package_dir, source, tmp_path) == ("history_segmentation", member)


def test_a_segmentation_that_differs_from_its_digest_is_refused(
    package_dir: Path, source: Path, tmp_path: Path
) -> None:
    segmentation = next(package_dir.glob("corpus/segmentation-*.json"))
    member = segmentation.relative_to(package_dir).as_posix()
    rewrite_member(package_dir, member, segmentation.read_bytes() + b"\n")
    assert refusal(package_dir, source, tmp_path) == ("history_segmentation", member)


def test_a_document_that_the_history_does_not_make_current_is_refused(
    package_dir: Path, source: Path, tmp_path: Path
) -> None:
    dropped: list[str] = []
    edit_json(
        package_dir,
        history_member(package_dir),
        lambda record: dropped.append(record["current"].pop()),
    )
    history = json.loads((package_dir / history_member(package_dir)).read_bytes())
    row = next(item for item in history["publications"] if item["publication"] == dropped[0])
    expected = ("history_document", f"corpus/{row['revision']}.md")
    assert refusal(package_dir, source, tmp_path) == expected


def test_a_document_whose_bytes_differ_from_its_publication_is_refused(
    package_dir: Path, source: Path, tmp_path: Path
) -> None:
    document = next(package_dir.glob("corpus/*.md"))
    member = document.relative_to(package_dir).as_posix()
    rewrite_member(package_dir, member, document.read_bytes() + b"\n")
    assert refusal(package_dir, source, tmp_path) == ("history_document", member)


@pytest.mark.parametrize("field", ["document_key", "document_part", "publication"])
def test_metadata_that_names_another_publication_is_refused(
    package_dir: Path, source: Path, tmp_path: Path, field: str
) -> None:
    metadata = next(package_dir.glob("corpus/*.metadata.json"))
    member = metadata.relative_to(package_dir).as_posix()
    edit_json(package_dir, member, lambda record: record.pop(field))
    expected = ("history_document", member.removesuffix(".metadata.json"))
    assert refusal(package_dir, source, tmp_path) == expected


@pytest.mark.parametrize("pattern", ["publication-history-*.json", "segmentation-*.json"])
def test_the_history_and_its_segmentation_are_required(
    package_dir: Path, source: Path, tmp_path: Path, pattern: str
) -> None:
    path = next(package_dir.glob(f"corpus/{pattern}"))
    member = path.relative_to(package_dir).as_posix()
    path.unlink()
    manifest = json.loads((package_dir / MANIFEST).read_bytes())
    manifest["members"] = [row for row in manifest["members"] if row["path"] != member]
    (package_dir / MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")
    assert refusal(package_dir, source, tmp_path) == ("missing_member", member)
