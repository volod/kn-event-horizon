"""Validate the reviewed lifecycle documents through the catalogue entry point."""

import json
from pathlib import Path

import pytest
import yaml

from kn.contracts.diagnostics import ContractError
from kn.contracts.document import read_document
from kn.sources.config import load_crawler_config
from kn.sources.seeds import reviewed_catalogue
from tests.sources.lifecycle_support import SOURCE, append_pause, stage_profile, stage_registry


@pytest.fixture
def registry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    stage_profile(tmp_path)
    return stage_registry(tmp_path, monkeypatch)


def test_reviews_preserve_proposal_cells_and_register_new_sources(registry: Path) -> None:
    by_id = {row["source_id"]: row for row in reviewed_catalogue()}
    assert {row["lifecycle_state"] for row in by_id.values()} == {
        "candidate",
        "investigating",
        "sampling_authorized",
        "approved",
        "enabled",
        "paused",
        "retired",
        "rejected",
    }
    added = by_id[SOURCE]
    assert added["original_id"] is None and added["proposal_row"] is None
    assert json.loads(added["registration_json"])["reference"] == "fixture-registration"
    assert json.loads(added["lifecycle_decisions_json"])[-1]["reference"] == "fixture-enable-1"
    rejected = by_id["space:row-9"]
    assert json.loads(rejected["lifecycle_decisions_json"])[-1]["reason"] == (
        "Permission could not be confirmed."
    )
    assert rejected["proposal_row"] == 9 and json.loads(rejected["proposal_values_json"])
    profile = registry.parents[1] / "snapshot.yaml"
    assert load_crawler_config(profile)["identity"]["source_id"] == SOURCE
    append_pause(registry)
    profile.unlink()
    paused = next(row for row in reviewed_catalogue() if row["source_id"] == SOURCE)
    assert paused["lifecycle_state"] == "paused"


@pytest.mark.parametrize(
    ("index", "updates", "rule"),
    [
        (0, {"source_id": "space:unknown"}, "sourceId"),
        (0, {"state": "enabled", "profile": "snapshot.yaml"}, "lifecycleTransition"),
        (6, {"date": "2026-11-01"}, "lifecycleDate"),
        (6, {"date": "2026-02-30"}, "lifecycleDate"),
        (9, {"reason": " "}, "rejectionReason"),
        (9, {"reason": None}, "rejectionReason"),
        (-1, {"profile": "../snapshot.yaml"}, "lifecycleProfile"),
        (-1, {"profile": "missing.yaml"}, "lifecycleProfile"),
        (-1, {"reference": "unrelated-approval"}, "lifecycleApproval"),
    ],
)
def test_invalid_decisions_have_stable_rules(
    registry: Path, index: int, updates: dict[str, str | None], rule: str
) -> None:
    document = read_document(registry)
    document["decisions"][index].update(updates)
    registry.write_text(yaml.safe_dump(document), encoding="ascii")
    with pytest.raises(ContractError) as error:
        reviewed_catalogue()
    assert error.value.rule == rule
    assert error.value.path.startswith("$/space/decisions/")


def test_enabled_decision_rejects_disabled_crawler(registry: Path) -> None:
    profile = registry.parents[1] / "snapshot.yaml"
    document = read_document(profile)
    document["approval"]["state"] = "approved"
    profile.write_text(yaml.safe_dump(document), encoding="ascii")
    with pytest.raises(ContractError) as error:
        reviewed_catalogue()
    assert error.value.rule == "enabledState"
    assert error.value.path == "$/space/decisions/12/profile/approval/state"


@pytest.mark.parametrize(
    ("source_id", "rule"),
    [("space:row-4", "duplicate"), ("gdelt:other", "sourceId"), ("unqualified", "sourceId")],
)
def test_registration_requires_a_new_qualified_id(
    registry: Path, source_id: str, rule: str
) -> None:
    document = read_document(registry)
    document["registrations"][0]["source_id"] = source_id
    registry.write_text(yaml.safe_dump(document), encoding="ascii")
    with pytest.raises(ContractError) as error:
        reviewed_catalogue()
    assert error.value.rule == rule
    assert error.value.path == "$/space/registrations/0/source_id"


def test_enabled_profile_cannot_resolve_outside_checkout(registry: Path) -> None:
    root = registry.parents[1]
    profile = root / "snapshot.yaml"
    outside = root.parent / f"{root.name}-profile.yaml"
    profile.rename(outside)
    profile.symlink_to(outside)
    with pytest.raises(ContractError) as error:
        reviewed_catalogue()
    assert error.value.rule == "lifecycleProfile"
