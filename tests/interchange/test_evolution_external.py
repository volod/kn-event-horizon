"""External schema-fact fixtures, limited to an adapter profile."""

import json
from pathlib import Path

from kn.interchange.evolution.facts import diff_schemas
from kn.interchange.evolution.facts_model import AdapterProfile, SchemaSnapshot

_CASES = json.loads(
    (
        Path(__file__).parents[1]
        / "fixtures"
        / "interchange"
        / "evolution"
        / "external-changes.json"
    ).read_text(encoding="ascii")
)


def test_each_external_change_has_its_declared_class() -> None:
    for case in _CASES["cases"]:
        report = diff_schemas(_snapshot(case["before"]), _snapshot(case["after"]), _profile(case))
        names = [item.change for item in report.changes]
        assert report.classification == case["classification"], case["name"]
        if case["change"] is None:
            assert names == [], case["name"]
        else:
            assert names == [case["change"]], case["name"]


def _snapshot(document: dict[str, object]) -> SchemaSnapshot:
    return SchemaSnapshot.model_validate(document)


def _profile(case: dict[str, object]) -> AdapterProfile:
    return AdapterProfile.model_validate(case["profile"])
