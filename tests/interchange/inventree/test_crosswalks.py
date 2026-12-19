"""A reviewed crosswalk is unique per category, targets a KN scheme, and says when it maps nothing."""

import logging
from pathlib import Path

import pytest

from kn.contracts.diagnostics import ContractError
from kn.interchange.inventree.crosswalks import Crosswalk, load_crosswalks
from kn.interchange.inventree.imports.batch import Collected
from kn.interchange.inventree.imports.classify_rows import assignments
from kn.interchange.inventree.imports.matched import Matched
from kn.interchange.inventree.imports.native import CATEGORIES, concept_id, native_snapshot
from kn.semantic.structure import Snapshot
from tests.interchange.inventree.test_native import SOURCE, _collected

INSTANCE = "inventree-test"
KN_SCHEME = "microelectronics.product_v1"
TARGET = f"{KN_SCHEME}.X"
RESISTORS = "KN Seed/Resistors"
ROW = (
    "  - instance: inventree-test\n"
    "    pathstring: KN Seed/Resistors\n"
    "    target_id: {target}\n"
    "    method: reviewed seed catalogue crosswalk\n"
    "    review_reference: '0120'\n"
)


def _collected_categories() -> Collected:
    return _collected(
        {
            "1": {"pk": 1, "name": "KN Seed", "parent": None, "pathstring": "KN Seed"},
            "3": {"pk": 3, "name": "Resistors", "parent": 1, "pathstring": RESISTORS},
        },
        {},
    )


def _row(pathstring: str, target: str) -> Crosswalk:
    return Crosswalk(
        instance=INSTANCE,
        pathstring=pathstring,
        target_id=target,
        method="reviewed seed catalogue crosswalk",
        review_reference="0120",
    )


def _previous(native: Snapshot) -> Snapshot:
    """A stored model: one reviewed KN scheme and this instance's native schemes."""
    return {
        "concept_schemes": [
            {"id": f"{KN_SCHEME}.scheme", "origin": "kb_normalized"},
            *native["concept_schemes"],
        ],
        "concepts": [
            {"id": TARGET, "scheme_id": f"{KN_SCHEME}.scheme", "parent_id": None},
            *native["concepts"],
        ],
    }


def test_two_rows_for_one_category_are_refused_when_the_file_loads(tmp_path: Path) -> None:
    path = tmp_path / "interchange" / "inventree"
    path.mkdir(parents=True)
    (path / "crosswalks.yaml").write_text(
        "format: kn.inventree.crosswalks.v1\ncrosswalks:\n"
        + ROW.format(target=TARGET)
        + ROW.format(target=f"{KN_SCHEME}.Y"),
        encoding="ascii",
    )
    with pytest.raises(ContractError):
        load_crosswalks(tmp_path, INSTANCE)


def test_a_crosswalk_to_a_native_concept_is_refused() -> None:
    collected = _collected_categories()
    native = native_snapshot(collected)
    other = concept_id(SOURCE, CATEGORIES, "1")
    with pytest.raises(ContractError):
        assignments(
            collected, Matched(), (_row(RESISTORS, other),), "d" * 64, native, _previous(native)
        )


def test_a_crosswalk_to_a_kn_concept_maps_its_category() -> None:
    collected = _collected_categories()
    native = native_snapshot(collected)
    extra, _evidence = assignments(
        collected, Matched(), (_row(RESISTORS, TARGET),), "d" * 64, native, _previous(native)
    )
    assert [(row["source_id"], row["target_id"]) for row in extra["concept_mappings"]] == [
        (concept_id(SOURCE, CATEGORIES, "3"), TARGET)
    ]


def test_a_crosswalk_whose_category_is_not_listed_is_reported(
    caplog: pytest.LogCaptureFixture,
) -> None:
    collected = _collected_categories()
    native = native_snapshot(collected)
    with caplog.at_level(logging.WARNING):
        extra, _evidence = assignments(
            collected,
            Matched(),
            (_row("KN Seed/Renamed", TARGET),),
            "d" * 64,
            native,
            _previous(native),
        )
    assert extra["concept_mappings"] == []
    assert "KN Seed/Renamed" in caplog.text
