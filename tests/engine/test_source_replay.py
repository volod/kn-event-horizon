"""A rebuild loads the pages of two sources again in the order in which they were loaded."""

import json
from copy import deepcopy
from datetime import UTC, datetime, tzinfo
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
import yaml

from kn import operations
from kn.archive import Archive
from kn.archive.model import Metadata
from kn.cli import main
from kn.engine import captures, replay
from kn.engine.replay_order import as_loaded, recorded_positions
from kn.evidence.store import evidence_tables
from kn.identity.journal import Journal
from tests.engine.conftest import ProfileFile, Site, build_database
from tests.engine.test_snapshot import invoke, rows
from tests.sources.lifecycle_support import SOURCE

OTHER = "space:fixture-other"
JANUARY, MARCH = datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 3, 1, tzinfo=UTC)


@pytest.fixture
def other(engine: sa.Engine, engine_registry: Path, profile: ProfileFile) -> ProfileFile:
    """A second enabled source that serves the same page."""
    manifest = yaml.safe_load(engine_registry.read_text(encoding="ascii"))
    for entries in (manifest["registrations"], manifest["decisions"]):
        entries += [
            {**item, "source_id": OTHER} | ({"profile": "other.yaml"} if "profile" in item else {})
            for item in entries
            if item["source_id"] == SOURCE
        ]
    engine_registry.write_text(yaml.safe_dump(manifest), encoding="ascii")
    copy = ProfileFile(profile.path.with_name("other.yaml"), deepcopy(profile.config))
    copy.config["identity"]["source_id"] = OTHER
    copy.save()
    build_database(engine, profile.path.parent)
    return copy


@pytest.mark.parametrize("other_first", [False, True])
def test_a_rebuild_keeps_the_order_of_two_sources(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    other: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    other_first: bool,
) -> None:
    """The capture times give the opposite order."""
    monkeypatch.setattr(operations, "engine_from_env", lambda: engine)
    loads = [other, profile] if other_first else [profile, other]
    for item, instant in zip(loads, (MARCH, JANUARY), strict=True):
        run_at(monkeypatch, instant, item, caplog)
    claims = evidence_tables()["claims"]
    stored = rows(engine, claims, "claim_key")
    order: list[str] = []
    original = replay._replay_http

    def spied(*given: Any) -> None:
        capture: Metadata = given[-1]
        order.append(capture.batch.source_id)
        original(*given)

    monkeypatch.setattr(replay, "_replay_http", spied)
    assert main(["--json", "db", "rebuild"]) == 0
    assert order == ([OTHER, SOURCE] if other_first else [SOURCE, OTHER])
    assert rows(engine, claims, "claim_key") == stored


def test_a_page_fetched_with_the_clock_set_back_is_restored(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(operations, "engine_from_env", lambda: engine)
    loaded = [run_at(monkeypatch, MARCH, profile, caplog)]
    payload = json.loads(site.body)
    payload["records"].append({**payload["records"][0], "id": "sat-late", "name": "Late"})
    site.body = json.dumps(payload).encode("ascii")
    loaded.append(run_at(monkeypatch, JANUARY, profile, caplog))
    recorded = recorded_positions(Journal(tmp_path))
    order = [
        item.batch.run_id for item in as_loaded(Archive.configured().iter_metadata(), recorded)
    ]
    assert list(dict.fromkeys(order)) == [loaded[1], loaded[0]]
    claims = evidence_tables()["claims"]
    stored = rows(engine, claims, "claim_key")
    assert main(["--json", "db", "rebuild"]) == 0
    assert rows(engine, claims, "claim_key") == stored


def run_at(
    monkeypatch: pytest.MonkeyPatch,
    instant: datetime,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
) -> str:
    """Run the source with a clock that stands at the instant."""

    class Stopped(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> datetime:
            return instant

    monkeypatch.setattr(captures, "datetime", Stopped)
    return str(invoke(profile, caplog)["run_id"])
