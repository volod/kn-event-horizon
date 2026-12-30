"""A prefetched package before and after an expiry, an ended source rule and a purge."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa

from kn.archive import Archive
from kn.archive.model import deletion_scope
from kn.engine import retention
from kn.engine.packages import relational
from kn.engine.packages.files import PackageLimits
from kn.engine.packages.staging import PackageStaging
from kn.engine.packages.storage import FILES, IMPORTS, ROWS, dataset_table
from tests.books.test_archive_load import invoke
from tests.engine.test_package_layout import FIXTURE, PACKAGE
from tests.engine.test_prefetched_run import GAUGES, SECOND_GAUGES
from tests.engine.test_prefetched_run import database as database

SCOPE = deletion_scope(GAUGES)
PURGE = {"purge_scopes": [SCOPE]}


class Datasets:
    """Two sources of one package. Only the first one is withdrawn."""

    def __init__(
        self,
        engine: sa.Engine,
        profiles: dict[str, Path],
        caplog: pytest.LogCaptureFixture,
        root: Path,
    ) -> None:
        self.engine, self.profiles, self.caplog, self.root = engine, profiles, caplog, root

    def run(self, source: str = GAUGES, code: int = 0) -> dict[str, Any]:
        reply: dict[str, Any] = invoke(
            self.caplog, "source", "run", str(self.profiles[source]), code=code
        )
        return reply

    def sweep(self, policy: dict[str, Any]) -> dict[str, Any]:
        """Apply a reviewed policy at the present time."""
        path = self.root / "retention.json"
        path.write_text(json.dumps(policy), encoding="ascii")
        reply: dict[str, Any] = invoke(
            self.caplog, "raw", "enforce-retention", "--policy", str(path)
        )
        return reply

    def expire(self, record_id: str) -> None:
        """Withdraw one capture, as the sweep does at its expiry, and reconcile the database."""
        Archive.configured().withdraw(record_id, "retention_expired", datetime.now(UTC))
        invoke(self.caplog, "raw", "enforce-retention")

    def rows(self) -> dict[str, list[tuple[object, ...]]]:
        with self.engine.connect() as connection:
            found = {}
            for name in (IMPORTS, FILES, ROWS):
                table = dataset_table(name)
                query = sa.select(table).order_by(*table.primary_key)
                found[name] = [tuple(row) for row in connection.execute(query)]
            typed = "SELECT dataset_source_id, label FROM space.gauges ORDER BY 1, id"
            found["typed"] = [tuple(row) for row in connection.execute(sa.text(typed))]
        return found

    def cited(self) -> dict[str, str]:
        table = dataset_table(IMPORTS)
        with self.engine.connect() as connection:
            query = sa.select(table.c.source_id, table.c.archive_record_id)
            return {row.source_id: row.archive_record_id for row in connection.execute(query)}

    def rebuilds_give_the_same(self) -> None:
        live = self.rows()
        for _ in range(2):
            invoke(self.caplog, "db", "rebuild")
            assert self.rows() == live


@pytest.fixture
def datasets(
    database: tuple[sa.Engine, dict[str, Path]],
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Datasets:
    engine, profiles = database
    monkeypatch.setattr(retention, "deployed_contracts", relational.deployed_contracts)
    monkeypatch.setenv("KN_FIXTURE_PACKAGE", str(FIXTURE))
    for source in (GAUGES, SECOND_GAUGES):
        name, limits = source.partition(":")[2], PackageLimits.from_profile(PACKAGE)
        PackageStaging(Archive.configured().root, "space", name, limits).fetch(FIXTURE)
    found = Datasets(engine, profiles, caplog, tmp_path)
    found.run(SECOND_GAUGES)
    return found


def test_a_new_capture_of_an_expired_package_restores_its_rows(datasets: Datasets) -> None:
    alone = datasets.rows()
    first = datasets.run()
    held = datasets.rows()
    datasets.expire(first["archive_record_id"])
    assert datasets.rows() == alone
    datasets.rebuilds_give_the_same()
    again = datasets.run()
    assert again["status"] == "success"
    assert datasets.cited()[GAUGES] == again["archive_record_id"] != first["archive_record_id"]
    after = datasets.rows()
    assert {name: after[name] for name in (FILES, ROWS, "typed")} == {
        name: held[name] for name in (FILES, ROWS, "typed")
    }
    assert datasets.run()["status"] == "not_modified"
    assert datasets.rows() == after
    datasets.rebuilds_give_the_same()


def test_an_ended_source_is_not_read_until_its_rule_ends(datasets: Datasets) -> None:
    alone = datasets.rows()
    datasets.run()
    datasets.sweep({"sources": {GAUGES: {"withdraw": True}}})
    refused = datasets.run(code=1)["error"]
    assert (refused["code"], refused["rule"]) == ("E_SOURCE_CONFIG", "retentionEnded")
    assert datasets.rows() == alone
    datasets.sweep({})
    assert datasets.run()["status"] == "success"
    datasets.rebuilds_give_the_same()


def test_a_purged_package_stays_out_until_a_rule_admits_it(datasets: Datasets) -> None:
    alone = datasets.rows()
    datasets.run()
    ended = {GAUGES: {"withdraw": True}}
    datasets.sweep({**PURGE, "sources": ended})
    datasets.sweep({})
    captures = Archive.configured().verify()["captures"]
    for _ in range(2):
        result = datasets.run()
        assert result["status"] == "partial"
        assert result["quality"]["conditions"] == ["content_purged"]
        assert datasets.rows() == alone
        invoke(datasets.caplog, "db", "rebuild")
    assert Archive.configured().verify()["captures"] == captures
    tomorrow = datetime.now(UTC) + timedelta(days=1)
    datasets.sweep({"readmit": {SCOPE: tomorrow.isoformat()}})
    assert datasets.run()["status"] == "partial"
    datasets.sweep({"readmit": {SCOPE: (tomorrow - timedelta(days=2)).isoformat()}})
    again = datasets.run()
    assert again["status"] == "success"
    assert datasets.cited()[GAUGES] == again["archive_record_id"]
    datasets.rebuilds_give_the_same()
