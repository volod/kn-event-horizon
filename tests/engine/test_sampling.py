"""Exercise reviewed sample admission through the source CLI."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import sqlalchemy as sa
import yaml

from kn.contracts.document import read_document
from kn.engine.runner import Archive
from kn.engine.state import BATCHES, CHECKPOINTS, state_table
from tests.engine.conftest import SOURCE, ProfileFile, Site
from tests.engine.test_snapshot import invoke, rows


@pytest.fixture
def engine_registry(engine_registry, profile: ProfileFile):
    document = read_document(engine_registry)
    document["decisions"] = [
        decision
        for decision in document["decisions"]
        if decision["source_id"] != SOURCE or decision["state"] == "investigating"
    ]
    document["decisions"].append(
        {
            "source_id": SOURCE,
            "state": "sampling_authorized",
            "approver": "fixture-approver",
            "reference": "fixture-sample",
            "date": "2026-11-25",
        }
    )
    engine_registry.write_text(yaml.safe_dump(document), encoding="ascii")
    profile.config["approval"].update(state="sampling_authorized", reference="fixture-sample")
    profile.config["approval"]["sampling"] = {
        "endpoints": list(profile.config["access"]["endpoints"]),
        "max_requests": 2,
        "max_bytes": 4096,
        "expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
    }
    del profile.config["verification"]
    profile.save()
    return engine_registry


def test_sample_commits_and_repeat_is_refused(
    engine: sa.Engine, site: Site, profile: ProfileFile, caplog: pytest.LogCaptureFixture
) -> None:
    profile.config["parse"]["entry_point"] = "kn.domains.space.draft:parse"
    profile.save()
    first = invoke(profile, caplog)
    assert (first["status"], first["requests_used"], first["bytes_received"]) == (
        "success",
        2,
        len(site.body),
    )
    capture = next(Archive.configured().iter_metadata())
    assert first["archive_record_id"] == capture.record_id
    assert rows(engine, state_table(BATCHES)) == rows(engine, state_table(CHECKPOINTS)) == []
    assert invoke(profile, caplog, exit_code=1)["error_code"] == "budget_exhausted"
    assert len(site.hits) == 2


@pytest.mark.parametrize(
    ("change", "rule"),
    [
        ("expired", "samplingExpired"),
        ("unreferenced", "required"),
        ("outside", "samplingEndpoint"),
    ],
)
def test_invalid_sample_makes_no_requests(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    change: str,
    rule: str,
) -> None:
    approval = profile.config["approval"]
    if change == "expired":
        approval["sampling"]["expires_at"] = "2000-01-01T00:00:00Z"
    elif change == "unreferenced":
        del approval["reference"]
    else:
        approval["sampling"]["endpoints"] = ["https://fixture.localhost/other"]
    profile.save()
    result = invoke(profile, caplog, exit_code=1)
    assert result["error"]["rule"] == rule
    assert site.hits == []


def test_bytes_are_cumulative_across_database_rebuild(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    from tests.engine.conftest import build_database

    profile.config["approval"]["sampling"].update(max_requests=8, max_bytes=len(site.body))
    profile.save()
    assert invoke(profile, caplog)["bytes_received"] == len(site.body)
    build_database(engine, tmp_path)
    refused = invoke(profile, caplog, exit_code=1)
    assert (refused["error_code"], refused["requests_used"]) == ("budget_exhausted", 0)
    assert len(site.hits) == 2


def test_sample_resume_recovers_committed_capture_after_budget_exhaustion(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from kn.engine import runner

    def interrupt(*args, **kwargs):
        raise RuntimeError("interrupted after capture")

    with monkeypatch.context() as patch:
        patch.setattr(runner, "finish", interrupt)
        with pytest.raises(RuntimeError, match="interrupted after capture"):
            runner.source_operation(profile.path, tmp_path)
    resumed = invoke(profile, caplog)
    assert resumed["attempt"] == 2
    assert resumed["requests_used"] == 2
    assert resumed["archive_record_id"] == next(Archive.configured().iter_metadata()).record_id
    assert len(site.hits) == 2


def test_sample_blocks_redirect_even_to_an_allowlisted_host(
    engine: sa.Engine, site: Site, profile: ProfileFile, caplog: pytest.LogCaptureFixture
) -> None:
    from tests.engine.conftest import Reply

    profile.config["access"]["redirect_policy"] = "allowlisted"
    profile.config["approval"]["sampling"]["max_requests"] = 5
    profile.save()
    site.routes["/snapshot"] = [Reply(302, headers={"Location": "/other"})]
    refused = invoke(profile, caplog, exit_code=1)
    assert refused["error_code"] == "permission_denied"
    assert [path for path, _ in site.hits] == ["/robots.txt", "/snapshot"]


def test_changed_limits_require_new_decision(
    engine: sa.Engine, site: Site, profile: ProfileFile, caplog: pytest.LogCaptureFixture
) -> None:
    assert invoke(profile, caplog)["status"] == "success"
    profile.config["approval"]["sampling"]["max_requests"] = 8
    profile.save()
    refused = invoke(profile, caplog, exit_code=1)
    assert refused["error"]["rule"] == "samplingDecisionChanged"
    assert len(site.hits) == 2
