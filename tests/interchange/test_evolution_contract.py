"""Contract diff fixtures and the version-bump gate."""

import json
from itertools import pairwise
from pathlib import Path

from kn.contracts.model import canonical
from kn.interchange.evolution.bump import actual_bump, bump_ok, required_bump
from kn.interchange.evolution.contract import classify
from kn.interchange.evolution.model import ContractView, parse_version
from kn.interchange.evolution.snapshot import load_contract_view
from kn.quality.project_root import discover_project_root

_FIXTURES = Path(__file__).parents[1] / "fixtures" / "interchange" / "evolution"
_CHANGES = json.loads((_FIXTURES / "contract-changes.json").read_text(encoding="ascii"))
_BUMPS = json.loads((_FIXTURES / "bumps.json").read_text(encoding="ascii"))


def test_each_contract_change_has_its_declared_class() -> None:
    for case in _CHANGES["cases"]:
        report = classify(_view(case["before"]), _view(case["after"]))
        assert report.classification == case["classification"], case["name"]
        assert [(item.key, item.change) for item in report.changes] == [
            (case["key"], case["change"])
        ]
        assert report.bump_ok, case["name"]


def test_each_bump_fixture_matches_the_gate() -> None:
    for case in _BUMPS["cases"]:
        before = parse_version(case["before"])
        required = required_bump(case["classification"], before, changed=case["changed"])
        actual = actual_bump(before, parse_version(case["after"]))
        assert bump_ok(required, actual) is case["ok"], case


def test_current_catalog_diffs_as_unchanged() -> None:
    root = discover_project_root() / "contracts" / "interchange"
    versions = sorted(
        (path for path in root.iterdir() if path.is_dir() and _semver(path.name)),
        key=lambda path: parse_version(path.name),
    )
    assert versions and versions[0].name == "0.1.0"
    view = load_contract_view(versions[0])
    report = classify(view, view)
    assert report.changes == ()
    assert report.required_bump == "none"
    assert report.bump_ok
    assert "part.mpn" in view.fields
    assert view.fields["interchange.identifier.namespace"].required is True
    for earlier, later in pairwise(versions):
        assert classify(load_contract_view(earlier), load_contract_view(later)).bump_ok


def test_wire_description_is_compatible_and_a_tighter_pattern_is_breaking(tmp_path: Path) -> None:
    _catalog(tmp_path / "0.1.0", "A note.", "^n$")
    _catalog(tmp_path / "0.1.1", "A comment.", "^n$")
    clarified = classify(
        load_contract_view(tmp_path / "0.1.0"), load_contract_view(tmp_path / "0.1.1")
    )
    assert [(item.change, item.classification) for item in clarified.changes] == [
        ("documentation", "compatible")
    ]
    assert clarified.bump_ok
    _catalog(tmp_path / "0.1.2", "A note.", "^n+$")
    narrowed = classify(
        load_contract_view(tmp_path / "0.1.0"), load_contract_view(tmp_path / "0.1.2")
    )
    assert [item.change for item in narrowed.changes] == ["meaning_change"]
    assert narrowed.classification == "breaking"
    assert narrowed.bump_ok is False


def test_wire_optional_to_required_is_breaking(tmp_path: Path) -> None:
    _catalog(tmp_path / "1.0.0", "A note.", "^n$", required=False)
    _catalog(tmp_path / "1.0.1", "A note.", "^n$", required=True)
    report = classify(
        load_contract_view(tmp_path / "1.0.0"), load_contract_view(tmp_path / "1.0.1")
    )
    assert [item.change for item in report.changes] == ["optional_to_required"]
    assert report.required_bump == "major"
    assert report.bump_ok is False


def _view(document: dict[str, object]) -> ContractView:
    return ContractView.model_validate(document)


def _semver(value: str) -> bool:
    try:
        parse_version(value)
    except ValueError:
        return False
    return True


def _catalog(path: Path, description: str, pattern: str, *, required: bool = False) -> None:
    path.mkdir()
    (path / "fields.json").write_text('{"fields": []}\n', encoding="ascii")
    (path / "classes.json").write_text('{"classes": []}\n', encoding="ascii")
    document = {
        "schema": [
            {
                "customProperties": [{"property": "kn.fieldId", "value": "interchange.note"}],
                "description": description,
                "logicalType": "string",
                "logicalTypeOptions": {"pattern": pattern},
                "name": "note",
                "required": required,
            }
        ]
    }
    (path / "contract.odcs.json").write_text(canonical(document), encoding="ascii")
