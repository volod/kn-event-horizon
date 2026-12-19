"""Native category and tag identifiers stay stable, and labels stay unique in a scheme."""

from datetime import UTC, datetime
from pathlib import Path

from kn.archive.model import BatchKey, Metadata, Retention
from kn.interchange.inventree.crosswalks import load_crosswalks
from kn.interchange.inventree.imports.batch import Collected, Item
from kn.interchange.inventree.imports.native import (
    CATEGORIES,
    TAGS,
    concept_id,
    namespace_id,
    native_snapshot,
)
from kn.interchange.inventree.profiles import load_profile
from tests.interchange.inventree.snapshot_edits import ROOT

SOURCE = "microelectronics:inventree-test"
AT = datetime(2026, 12, 17, 18, 7, tzinfo=UTC)


def _capture() -> Metadata:
    return Metadata(
        key="page.part_category.0001",
        batch=BatchKey(
            domain="microelectronics",
            source_id=SOURCE,
            run_id="run",
            batch_id="inventree-import",
        ),
        record_id="urn:uuid:00000000-0000-0000-0000-000000000001",
        fetch_id="urn:uuid:00000000-0000-0000-0000-000000000002",
        origin_uri="https://inventree-test.localhost/api/part/category/",
        fetched_at=AT,
        kind="response",
        status=200,
        mime_type="application/json",
        payload_sha256="a" * 64,
        payload_size=2,
        config_sha256="b" * 64,
        code_sha256="c" * 64,
        retention=Retention(
            access="owner_private", deletion_scope="microelectronics.inventree-test"
        ),
        http=None,
        request_sha256=None,
        revisit_of=None,
        decoded_size=None,
    )


def _item(resource: str, key: str, native: dict[str, object]) -> Item:
    return Item(resource, key, native, f"/results/{int(key) - 1}", _capture())


def _collected(
    categories: dict[str, dict[str, object]], tags: dict[str, dict[str, object]]
) -> Collected:
    adapter = load_profile(ROOT / "interchange/inventree/profiles/api-570.yaml")
    collected = Collected(
        BatchKey(
            domain="microelectronics",
            source_id=SOURCE,
            run_id="run",
            batch_id="inventree-import",
        ),
        _capture(),
        {},
        adapter,
        {},
    )
    collected.items["part_category"] = {
        key: _item("part_category", key, native) for key, native in categories.items()
    }
    collected.items["tag"] = {key: _item("tag", key, native) for key, native in tags.items()}
    return collected


def test_category_identifiers_follow_the_instance_and_the_primary_key() -> None:
    collected = _collected(
        {
            "1": {"pk": 1, "name": "KN Seed", "parent": None, "pathstring": "KN Seed"},
            "3": {
                "pk": 3,
                "name": "Resistors",
                "parent": 1,
                "pathstring": "KN Seed/Resistors",
                "description": "Fixed resistors",
            },
        },
        {"1": {"pk": 1, "name": "KN-SEED-EVAL", "slug": "kn-seed-eval"}},
    )
    snapshot = native_snapshot(collected)
    resistors = concept_id(SOURCE, CATEGORIES, "3")
    assert namespace_id("microelectronics:vl-itree", CATEGORIES) == (
        "microelectronics.inventree_vl_itree_categories"
    )
    assert {row["id"] for row in snapshot["concepts"]} >= {resistors, concept_id(SOURCE, TAGS, "1")}
    parent = next(row["parent_id"] for row in snapshot["concepts"] if row["id"] == resistors)
    assert parent == concept_id(SOURCE, CATEGORIES, "1")
    labels = {row["term_id"]: row["label"] for row in snapshot["labels"]}
    assert labels[resistors] == "Resistors"
    again = native_snapshot(collected)
    assert [row["id"] for row in again["concepts"]] == [row["id"] for row in snapshot["concepts"]]


def test_repeated_tag_names_use_the_slug() -> None:
    collected = _collected(
        {},
        {
            "1": {"pk": 1, "name": "eval", "slug": "eval-a"},
            "2": {"pk": 2, "name": "eval", "slug": "eval-b"},
        },
    )
    labels = {row["term_id"]: row["label"] for row in native_snapshot(collected)["labels"]}
    assert labels[concept_id(SOURCE, TAGS, "1")] == "eval-a"
    assert labels[concept_id(SOURCE, TAGS, "2")] == "eval-b"


def test_repeated_category_names_use_the_path_string() -> None:
    collected = _collected(
        {
            "1": {"pk": 1, "name": "Passives", "parent": None, "pathstring": "A/Passives"},
            "2": {"pk": 2, "name": "Passives", "parent": None, "pathstring": "B/Passives"},
        },
        {},
    )
    labels = {row["term_id"]: row["label"] for row in native_snapshot(collected)["labels"]}
    assert labels[concept_id(SOURCE, CATEGORIES, "1")] == "A/Passives"
    assert labels[concept_id(SOURCE, CATEGORIES, "2")] == "B/Passives"


def test_a_vanished_category_stays_as_a_deprecated_concept() -> None:
    first = native_snapshot(
        _collected({"1": {"pk": 1, "name": "KN Seed", "parent": None, "pathstring": "KN Seed"}}, {})
    )
    second = native_snapshot(_collected({}, {}), first)
    gone = concept_id(SOURCE, CATEGORIES, "1")
    status = next(row["status"] for row in second["terms"] if row["id"] == gone)
    assert status == "deprecated"


def test_the_reviewed_crosswalk_file_maps_nothing_until_a_row_is_added() -> None:
    assert load_crosswalks(ROOT, "vl-itree") == ()


def test_a_reviewed_row_is_loaded_only_for_its_instance(tmp_path: Path) -> None:
    path = tmp_path / "interchange" / "inventree"
    path.mkdir(parents=True)
    (path / "crosswalks.yaml").write_text(
        "format: kn.inventree.crosswalks.v1\n"
        "crosswalks:\n"
        "  - instance: inventree-test\n"
        "    pathstring: KN Seed/Passives/Resistors\n"
        "    target_id: microelectronics.product_v1.X\n"
        "    method: reviewed seed catalogue crosswalk\n"
        "    review_reference: '0119'\n",
        encoding="ascii",
    )
    loaded = load_crosswalks(tmp_path, "inventree-test")
    assert len(loaded) == 1
    assert loaded[0].pathstring == "KN Seed/Passives/Resistors"
    assert load_crosswalks(tmp_path, "vl-itree") == ()
