"""The committed catalogs are the supply matrix and identity profiles, frozen on purpose."""

from pathlib import Path
from typing import Any, get_args

from kn.contracts.exports import artifact_json
from kn.contracts.physical import extensions
from kn.evidence.vocabulary import MissingReason
from kn.identity.model import Authority
from kn.identity.profiles import Profile
from kn.interchange import load
from kn.interchange.model import (
    AUTHORITIES,
    CHANGES,
    EXPORT_POLICIES,
    LIFECYCLE_STATES,
    MISSING_REASONS,
    PURPOSES,
)
from kn.review.model import Purpose
from kn.supply.contract import columns, supply_contract
from kn.supply.coverage import check
from tests.interchange.catalog_oracle import TAGGED, class_catalog, field_catalog

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "contracts" / "interchange" / "0.1.0"
PROFILES = ROOT / "contracts" / "core" / "identity" / "match-profiles"


def test_committed_catalogs_match_the_oracle() -> None:
    assert (CATALOG / "fields.json").read_text(encoding="ascii") == artifact_json(
        field_catalog(ROOT)
    )
    assert (CATALOG / "classes.json").read_text(encoding="ascii") == artifact_json(
        class_catalog(ROOT)
    )


def test_committed_contract_matches_its_readable_source() -> None:
    from tests.interchange.contract_source import build_contract

    text = (CATALOG / "contract.odcs.json").read_text(encoding="ascii")
    assert text == artifact_json(build_contract())


def test_every_matrix_field_is_exposed_with_its_storage_shape() -> None:
    contract = load(ROOT)
    coverage = check(ROOT)
    matrix = {field.id: field for group in coverage.groups for field in group.fields}
    stored = columns(supply_contract())
    assert set(contract.fields_by_id) == set(matrix)
    classes = {f"core.{field.owner_class}" for field in matrix.values()}
    assert set(contract.classes_by_id) == classes
    for field_id, spec in contract.fields_by_id.items():
        if matrix[field_id].type == "classification":
            assert (spec.storage_field_id, spec.value_kind) == (TAGGED, "concept")
            continue
        column = stored[field_id][1]
        units = extensions(column).get("units", {})
        assert spec.storage_field_id == field_id
        assert spec.compatibility == "stable"
        assert spec.aliases == ()
        assert spec.logical_type == column.logical_type
        assert spec.enum == column.enum
        assert spec.partial_date is column.partial_date
        assert spec.unit == units.get("normalizedUnit")
        assert spec.classes == (f"core.{matrix[field_id].owner_class}",)


def test_object_classes_copy_the_match_profiles() -> None:
    contract = load(ROOT)
    for path in sorted(PROFILES.glob("*.json")):
        profile = Profile.model_validate_json(path.read_text(encoding="utf-8"))
        spec = contract.classes_by_id[profile.entity_class]
        assert spec.kind == "object"
        assert spec.blocking_keys == profile.blocking_keys
        assert [(item.field_id, item.normalizer) for item in spec.attributes] == [
            (item.field_id, item.normalizer) for item in profile.attributes
        ]


def test_closed_vocabularies_match_the_odcs_enums() -> None:
    contract = load(ROOT)
    assert get_args(MissingReason.__value__) == MISSING_REASONS
    assert get_args(Purpose) == PURPOSES
    assert get_args(Authority) == AUTHORITIES
    assert _enum(contract.document, "field", "missing_reason") == list(MISSING_REASONS)
    assert _enum(contract.document, "field", "change") == list(CHANGES)
    assert "removed" not in CHANGES
    assert _enum(contract.document, "verification", "purpose") == list(PURPOSES)
    assert _enum(contract.document, "lifecycle", "state") == list(LIFECYCLE_STATES)
    assert _enum(contract.document, "rights", "profile") == list(EXPORT_POLICIES)


def _enum(document: dict[str, Any], element: str, name: str) -> list[str]:
    schema = next(item for item in document["schema"] if item["name"] == element)
    prop = next(item for item in schema["properties"] if item["name"] == name)
    return next(item["value"] for item in prop["customProperties"] if item["property"] == "kn.enum")
