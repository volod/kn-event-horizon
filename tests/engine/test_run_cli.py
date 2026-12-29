"""Admission for source execution precedes archive or database setup."""

import json
from pathlib import Path

import pytest

from kn.cli import main

CANDIDATE = Path(__file__).parents[1] / "sources/fixtures/config/http.yaml"


@pytest.mark.parametrize("action", ["run", "replay"])
def test_candidate_profile_is_not_executable(action: str, caplog: pytest.LogCaptureFixture) -> None:
    arguments = ["--json", "source", action, str(CANDIDATE)]
    if action == "replay":
        arguments.extend(["--archive-run-id", "fixture-run"])
    assert main(arguments) == 1
    error = json.loads(caplog.records[-1].message)["error"]
    assert (error["code"], error["path"], error["rule"]) == (
        "E_SOURCE_CONFIG",
        "$/approval/state",
        "enabledState",
    )


def test_reviewed_https_endpoint_can_use_auth_and_conditionals(tmp_path: Path) -> None:
    import yaml

    from kn.engine.profile import http_profile
    from kn.sources.config import load_runtime_config
    from tests.sources.lifecycle_support import stage_profile

    path = stage_profile(tmp_path)
    config = yaml.safe_load(path.read_text(encoding="ascii"))
    config["access"].update(
        endpoints=["https://data.example.com/v1/snapshot"],
        allowed_hosts=["data.example.com"],
        auth_env="TEST_SOURCE_TOKEN",
        redirect_policy="allowlisted",
        conditional_requests={"etag": True, "last_modified": True},
    )
    path.write_text(yaml.safe_dump(config), encoding="ascii")
    assert (
        http_profile(load_runtime_config(path)).endpoint == "https://data.example.com/v1/snapshot"
    )


def test_sampling_without_decision_reference_fails_validation(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    import yaml

    config = yaml.safe_load(CANDIDATE.read_text(encoding="ascii"))
    config["approval"] = {
        "state": "sampling_authorized",
        "approver": "fixture-owner",
        "sampling": {
            "endpoints": list(config["access"]["endpoints"]),
            "max_requests": 2,
            "max_bytes": 4096,
            "expires_at": "2099-01-01T00:00:00Z",
        },
    }
    path = tmp_path / "sample.yaml"
    path.write_text(yaml.safe_dump(config), encoding="ascii")
    assert main(["--json", "source", "run", str(path)]) == 1
    error = json.loads(caplog.records[-1].message)["error"]
    assert (error["path"], error["rule"]) == ("$/approval/reference", "required")
