"""An import reads native categories and tags, and classifies only through a reviewed crosswalk."""

import pytest
import sqlalchemy as sa

from kn.archive import Archive
from kn.contracts.sqlalchemy import metadata
from kn.engine.retention import enforce_retention
from kn.identity.model import Merge
from kn.interchange.inventree.crosswalks import Crosswalk
from kn.interchange.inventree.imports import classify as classify_mod
from kn.interchange.inventree.imports.classify_rows import TAG_METHOD
from kn.interchange.inventree.imports.native import CATEGORIES, TAGS, concept_id, namespace_id
from kn.semantic.structure import semantic_contract
from tests.archive.withdrawals import chosen
from tests.engine.test_retired_records import _change
from tests.interchange.inventree.import_support import (
    INSTANCE,
    SOURCE,
    ProfileFile,
    current_ledger,
    objects,
    rebuild_all,
    run,
)
from tests.interchange.inventree.instance_site import InstanceSite

TARGET = "microelectronics.product_v1.X"
RESISTORS = "KN Seed/Passives/Resistors"


def _rows(engine: sa.Engine, table: str) -> list[dict[str, object]]:
    model = metadata(semantic_contract()).tables[f"semantic.{table}"]
    with engine.connect() as connection:
        return [dict(row) for row in connection.execute(sa.select(model)).mappings()]


def _labels(engine: sa.Engine) -> dict[str, str]:
    return {str(row["term_id"]): str(row["label"]) for row in _rows(engine, "labels")}


def _part_ids(profile: ProfileFile) -> dict[str, str]:
    return {
        row.counterpart_key: row.kn_id
        for row in current_ledger(profile).bindings
        if row.resource == "part"
    }


def _offer_ids(profile: ProfileFile) -> dict[str, str]:
    return {
        row.counterpart_key: row.kn_id
        for row in current_ledger(profile).bindings
        if row.resource == "supplier_part"
    }


def _assert_semantic_reads(report: dict[str, object]) -> None:
    unmapped = report["unmapped_fields"]
    assert isinstance(unmapped, dict)
    assert "category" not in unmapped.get("part", {})
    assert "tags" not in unmapped.get("part", {})
    assert "tags" not in unmapped.get("supplier_part", {})
    assert "name" not in unmapped.get("part_category", {})
    assert "name" not in unmapped.get("tag", {})


def _assert_native_categories(engine: sa.Engine) -> None:
    labels = _labels(engine)
    resistors = concept_id(SOURCE, CATEGORIES, "3")
    assert labels[resistors] == "Resistors"
    assert labels[concept_id(SOURCE, CATEGORIES, "4")] == "Capacitors"
    schemes = {row["id"]: row["origin"] for row in _rows(engine, "concept_schemes")}
    assert schemes[f"{namespace_id(SOURCE, CATEGORIES)}.scheme"] == "native"
    concepts = {row["id"]: row for row in _rows(engine, "concepts")}
    assert concepts[resistors]["parent_id"] == concept_id(SOURCE, CATEGORIES, "2")


def _assert_native_tags(engine: sa.Engine, profile: ProfileFile) -> None:
    tags = _rows(engine, "entity_tags")
    tagged = {(row["entity_id"], row["concept_id"]) for row in tags}
    parts = _part_ids(profile)
    offers = _offer_ids(profile)
    assert (parts["1"], concept_id(SOURCE, TAGS, "1")) in tagged
    assert (offers["1"], concept_id(SOURCE, TAGS, "2")) in tagged
    classified = {
        row["concept_id"] for row in tags if row["method"] == "reviewed analyst crosswalk"
    }
    assert TARGET not in classified


def test_categories_and_tags_become_native_concepts_and_entity_tags(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
) -> None:
    result = run(instance_profile, caplog)
    assert (result["status"], result["requests_used"]) == ("success", 33)
    _assert_semantic_reads(instance_profile.report(str(result["run_id"])))
    _assert_native_categories(import_engine)
    _assert_native_tags(import_engine, instance_profile)
    assert objects(import_engine)


@pytest.mark.heavy
def test_a_reviewed_crosswalk_classifies_only_the_mapped_category(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run(instance_profile, caplog)
    mapping = Crosswalk(
        instance=INSTANCE,
        pathstring=RESISTORS,
        target_id=TARGET,
        method="reviewed seed catalogue crosswalk",
        review_reference="0119",
    )
    monkeypatch.setattr(classify_mod, "load_crosswalks", lambda _root, _instance: (mapping,))
    rebuild_all(import_engine, instance_profile.data_dir)
    parts = _part_ids(instance_profile)
    tags = _rows(import_engine, "entity_tags")
    classified = {
        row["entity_id"]
        for row in tags
        if row["concept_id"] == TARGET and row["method"] == "reviewed analyst crosswalk"
    }
    assert classified == {parts["1"]}
    assert parts["2"] not in classified
    _assert_native_tags_after_crosswalk(import_engine, instance_profile, tags)
    first = {(row["record_id"], row["entity_id"], row["concept_id"]) for row in tags}
    rebuild_all(import_engine, instance_profile.data_dir)
    again = {
        (row["record_id"], row["entity_id"], row["concept_id"])
        for row in _rows(import_engine, "entity_tags")
    }
    assert again == first
    _assert_native_categories(import_engine)


def _assert_native_tags_after_crosswalk(
    engine: sa.Engine, profile: ProfileFile, tags: list[dict[str, object]]
) -> None:
    native_tags = {
        (row["entity_id"], row["concept_id"]) for row in tags if row["method"] == "InvenTree tag"
    }
    parts = _part_ids(profile)
    offers = _offer_ids(profile)
    assert (parts["1"], concept_id(SOURCE, TAGS, "1")) in native_tags
    assert (offers["1"], concept_id(SOURCE, TAGS, "2")) in native_tags
    native = concept_id(SOURCE, CATEGORIES, "3")
    mappings = _rows(engine, "concept_mappings")
    assert any(
        row["source_id"] == native
        and row["target_id"] == TARGET
        and row["mapping_type"] == "analyst_crosswalk"
        for row in mappings
    )


def _native_tags(engine: sa.Engine) -> set[tuple[object, object]]:
    return {
        (row["entity_id"], row["concept_id"])
        for row in _rows(engine, "entity_tags")
        if row["method"] == TAG_METHOD
    }


def test_a_native_tag_follows_its_object_through_a_merge_and_a_rebuild(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
) -> None:
    run(instance_profile, caplog)
    offers = _offer_ids(instance_profile)
    moved, survivor = offers["1"], offers["2"]
    tag = concept_id(SOURCE, TAGS, "2")
    assert (moved, tag) in _native_tags(import_engine)
    _change(import_engine, instance_profile.data_dir, Merge(kn_id=moved, survivor=survivor))
    after = _native_tags(import_engine)
    assert (survivor, tag) in after and moved not in {entity for entity, _ in after}
    rebuild_all(import_engine, instance_profile.data_dir)
    assert _native_tags(import_engine) == after
    run(instance_profile, caplog)
    assert _native_tags(import_engine) == after


def test_a_withdrawn_page_takes_the_native_tags_that_it_states(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
) -> None:
    run(instance_profile, caplog)
    offers = {entity for entity in _offer_ids(instance_profile).values()}
    before = _native_tags(import_engine)
    assert offers & {entity for entity, _ in before}
    archive = Archive.configured()
    page = next(item for item in archive.iter_metadata() if item.key == "page.supplier_part.0001")
    with chosen(page.record_id), import_engine.begin() as connection:
        enforce_retention(connection, archive, instance_profile.data_dir, page.fetched_at, None)
    swept = _native_tags(import_engine)
    rebuild_all(import_engine, instance_profile.data_dir)
    assert _native_tags(import_engine) == swept
    assert swept == {item for item in before if item[0] not in offers}
