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
from kn.identity.model import Version
from tests.engine.conftest import ProfileFile, Site, build_database
from tests.engine.test_mapped_run import body, configure
from tests.engine.test_snapshot import invoke, rows
from tests.sources.lifecycle_support import SOURCE

OTHER = "space:fixture-other"
JANUARY, FEBRUARY, MARCH, APRIL = (datetime(2026, month, 1, tzinfo=UTC) for month in range(1, 5))
STORED = {
    "claims": "claim_key",
    "claim_confirmations": "confirmation_id",
    "canonical_facts": "fact_version_id",
    "review_items": "item_id",
}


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
    monkeypatch.setattr(operations, "engine_from_env", lambda role="reader": engine)
    loads = [other, profile] if other_first else [profile, other]
    for item, instant in zip(loads, (MARCH, JANUARY), strict=True):
        run_at(monkeypatch, instant, item, caplog)
    claims = evidence_tables()["claims"]
    stored = rows(engine, claims, "claim_key")
    order: list[str] = []
    original = replay._replay_http

    def spied(*given: Any, **named: Any) -> None:
        capture: Metadata = given[-1]
        order.append(capture.batch.source_id)
        original(*given, **named)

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
    monkeypatch.setattr(operations, "engine_from_env", lambda role="reader": engine)
    loaded = [run_at(monkeypatch, MARCH, profile, caplog)]
    payload = json.loads(site.body)
    payload["records"].append({**payload["records"][0], "id": "sat-late", "name": "Late"})
    site.body = json.dumps(payload).encode("ascii")
    loaded.append(run_at(monkeypatch, JANUARY, profile, caplog))
    recorded = recorded_positions(Journal(tmp_path))
    order = [
        item.batch.run_id for item in as_loaded(Archive.configured().iter_metadata(), recorded)
    ]
    assert list(dict.fromkeys(order)) == loaded
    claims = evidence_tables()["claims"]
    stored = rows(engine, claims, "claim_key")
    assert main(["--json", "db", "rebuild"]) == 0
    assert rows(engine, claims, "claim_key") == stored


# The clock at each fetch of version 1, of the same page again (or none) and of version 2.
CLOCKS = [
    pytest.param(MARCH, None, FEBRUARY, id="set-back"),
    pytest.param(MARCH, APRIL, FEBRUARY, id="unchanged-before"),
    pytest.param(MARCH, JANUARY, FEBRUARY, id="unchanged-after"),
    pytest.param(FEBRUARY, MARCH, APRIL, id="in-order"),
]


@pytest.mark.parametrize(("first", "again", "second"), CLOCKS)
def test_a_source_that_numbers_its_versions_is_restored_after_the_clock_was_set_back(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    first: datetime,
    again: datetime | None,
    second: datetime,
) -> None:
    """The second version supersedes the claims of the first one, whatever the capture times say."""
    monkeypatch.setattr(operations, "engine_from_env", lambda role="reader": engine)
    configure(profile)
    profile.config["mapping"]["version_field"] = "revision"
    profile.save()
    record = {"_class": "satellite", "id": "sat-1", "name": "Sich", "code": "S1"}
    site.body = body([{**record, "revision": 1}])
    assert run_at(monkeypatch, first, profile, caplog)
    if again is not None:
        run_at(monkeypatch, again, profile, caplog)
    site.body = body([{**record, "name": "Sich-2", "revision": 2}])
    run_at(monkeypatch, second, profile, caplog)

    journal = Journal(tmp_path)
    versions = [item.payload for item in journal.read() if isinstance(item.payload, Version)]
    assert [(item.version, item.observed_at) for item in versions] == [("1", first), ("2", second)]
    stored = {name: rows(engine, evidence_tables()[name], key) for name, key in STORED.items()}
    assert any(row["supersedes"] for row in stored["claims"])
    events = journal.path.read_bytes()
    for _ in range(2):
        assert main(["--json", "db", "rebuild"]) == 0
        assert journal.path.read_bytes() == events
        for name, key in STORED.items():
            assert rows(engine, evidence_tables()[name], key) == stored[name], name


def test_a_page_that_returns_after_an_empty_one_is_loaded_again_in_a_rebuild(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The journal names the page that returns, although its content is that of the first one."""
    monkeypatch.setattr(operations, "engine_from_env", lambda role="reader": engine)
    configure(profile)
    profile.save()
    page = body([{"_class": "satellite", "id": "sat-1", "name": "Sich", "code": "S1"}])
    for instant, content in ((MARCH, page), (JANUARY, body([])), (APRIL, page)):
        site.body = content
        run_at(monkeypatch, instant, profile, caplog)
    confirmations = evidence_tables()["claim_confirmations"]
    stored = rows(engine, confirmations, "confirmation_id")
    # One for the name and one for the code.
    assert [row["observed_at"] for row in stored] == [APRIL, APRIL]
    events = Journal(tmp_path).path.read_bytes()
    assert main(["--json", "db", "rebuild"]) == 0
    assert rows(engine, confirmations, "confirmation_id") == stored
    assert Journal(tmp_path).path.read_bytes() == events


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
