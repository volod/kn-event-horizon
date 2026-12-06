"""Exercise the reviewed SATCOM profile with the existing local package fixture."""

import json
from pathlib import Path

import pytest

from kn.domains.space.satcom.adapter import adapter
from kn.engine.packages.files import snapshot_identity
from kn.engine.packages.profile import PackageProfile
from kn.sources.config import load_crawler_config
from kn.sources.seeds import reviewed_catalogue

ROOT = Path(__file__).resolve().parents[4]
PROFILE = "domains/space/sources/satcom.yaml"


def test_enabled_profile_matches_registry_and_accepts_satcom_fixture(
    source_package: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = load_crawler_config(ROOT / PROFILE)
    source_id = config["identity"]["source_id"]
    row = next(row for row in reviewed_catalogue() if row["source_id"] == source_id)
    decision = json.loads(row["lifecycle_decisions_json"])[-1]
    assert row["proposal_row"] is None
    assert row["lifecycle_state"] == config["approval"]["state"] == decision["state"] == "enabled"
    assert decision["profile"] == PROFILE
    assert decision["approver"] == config["approval"]["approver"] == config["rights"]["reviewer"]
    assert decision["reference"] == config["approval"]["reference"]
    assert config["schedule"]["manual"] is True
    assert config["rights"]["export_policy"] == "owner_private"
    assert config["raw"]["retention_days"] == config["rights"]["retention_days"] == 3650

    profile = PackageProfile.from_config(config)
    monkeypatch.setenv("KN_SATCOM_SOURCE", str(source_package))
    files = profile.files(tmp_path, tmp_path / "archive")
    profile.layout.validate_files(files)
    projection = adapter.prepare(files, source_id, adapter.configure(config))
    assert projection.record_count == 168
    assert projection.access == "forbidden"
    assert projection.origin_uri == f"urn:kn:package:{source_id}:{snapshot_identity(files)}"
