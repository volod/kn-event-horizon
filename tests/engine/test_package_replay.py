"""A package replays after the captures that were loaded before it, whatever its producer's date."""

import json
from datetime import UTC, datetime, tzinfo
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa

from kn import operations
from kn.archive import Archive
from kn.cli import main
from kn.engine import captures, replay
from kn.engine.replay_order import as_loaded, recorded_positions
from kn.evidence.store import evidence_tables
from kn.identity.journal import Journal
from kn.interchange import importer
from kn.interchange.load import load
from kn.quality.project_root import discover_project_root
from tests.engine.conftest import ProfileFile, Site
from tests.engine.test_snapshot import invoke, rows
from tests.integration.test_interchange_import import _organization, _sealed
from tests.interchange.builders import ORG


@pytest.mark.parametrize("package_first", [False, True])
def test_a_rebuild_keeps_the_order_of_a_package_and_a_page(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    package_first: bool,
) -> None:
    monkeypatch.setattr(operations, "engine_from_env", lambda: engine)
    # The package's date is on the other side of the page's capture time.
    as_of = "2099-01-01T00:00:00Z" if package_first else "2026-02-01T00:00:00Z"
    path = tmp_path / "package.zip"
    record = _organization(ORG, "Package Instruments")
    path.write_bytes(_sealed(load(discover_project_root()), record, as_of=as_of))

    def package() -> None:
        with engine.begin() as connection:
            importer.import_package(path, tmp_path, connection=connection, producer="local")

    steps = [package, lambda: invoke(profile, caplog)]
    for step in steps if package_first else reversed(steps):
        step()
    order: list[str] = []
    for module, name in ((importer, "replay_interchange"), (replay, "_replay_http")):
        original = getattr(module, name)

        def spied(*given: Any, _name: str = name, _original: Any = original) -> Any:
            order.append(_name)
            return _original(*given)

        monkeypatch.setattr(module, name, spied)
    assert main(["--json", "db", "rebuild"]) == 0
    expected = ["replay_interchange", "_replay_http"]
    assert order == (expected if package_first else expected[::-1])


def test_a_page_fetched_with_the_clock_set_back_is_restored_and_moves_no_package(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(operations, "engine_from_env", lambda: engine)
    record = _organization(ORG, "Package Instruments")
    path = tmp_path / "package.zip"
    path.write_bytes(_sealed(load(discover_project_root()), record, as_of="2026-02-01T00:00:00Z"))
    loaded = [_at(monkeypatch, datetime(2026, 3, 1, tzinfo=UTC), profile, caplog)]
    with engine.begin() as connection:
        importer.import_package(path, tmp_path, connection=connection, producer="local")
    payload = json.loads(site.body)
    payload["records"].append({**payload["records"][0], "id": "sat-late", "name": "Late"})
    site.body = json.dumps(payload).encode("ascii")
    loaded.append(_at(monkeypatch, datetime(2026, 1, 1, tzinfo=UTC), profile, caplog))
    order = [
        item.batch.run_id if item.batch.batch_id != "interchange" else "package"
        for item in as_loaded(
            Archive.configured().iter_metadata(), recorded_positions(Journal(tmp_path))
        )
    ]
    assert list(dict.fromkeys(order)) == [loaded[1], loaded[0], "package"]
    claims = evidence_tables()["claims"]
    stored = rows(engine, claims, "claim_key")
    assert main(["--json", "db", "rebuild"]) == 0
    assert rows(engine, claims, "claim_key") == stored


def _at(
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
