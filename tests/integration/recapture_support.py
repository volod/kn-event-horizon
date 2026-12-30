"""A scripted instance whose imports expire, for tests of what is left and what comes back."""

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa

from kn import operations
from kn.archive import Archive
from kn.cli import main
from kn.identity import lifecycle
from kn.identity.journal import Journal
from kn.identity.lifecycle_reviews import Change, ReviewDetails
from kn.identity.model import SourceKey
from tests.integration.test_identity_lifecycle import REVIEWER
from tests.interchange.inventree.import_support import (
    INSTANCE,
    SOURCE,
    ProfileFile,
    claims,
    rebuild_all,
    run,
    signature,
)
from tests.interchange.inventree.instance_site import InstanceSite


@dataclass
class Instance:
    engine: sa.Engine
    profile: ProfileFile
    site: InstanceSite
    caplog: pytest.LogCaptureFixture
    root: Path
    expiries: list[datetime] = field(default_factory=list)

    def run(self) -> dict[str, Any]:
        result = run(self.profile, self.caplog)
        self.expiries.append(
            max(
                item.retention.expires_at
                for item in Archive(self.root / "archive").iter_metadata()
                if item.retention.expires_at is not None
            )
        )
        return result

    def sweep(self, *, until: int = 0, policy: dict[str, Any] | None = None) -> dict[str, Any]:
        command = ["--json", "raw", "enforce-retention"]
        if policy is not None:
            path = self.root / "retention.json"
            path.write_text(json.dumps(policy), encoding="ascii")
            command += ["--policy", str(path)]
        if until:
            command += ["--at", self.expiries[until - 1].isoformat()]
        assert main(command) == 0
        found: dict[str, Any] = json.loads(self.caplog.messages[-1])
        return found

    def cited(self) -> set[str]:
        """The runs whose captures the claims cite."""
        archive = Archive(self.root / "archive")
        found = {row["fetch_id"] for row in claims(self.engine)}
        return {archive.metadata(item).batch.run_id for item in found}

    def stated(self, record: str) -> dict[str, tuple[str | None, str]]:
        """The original value of each claim of a record, and the run whose capture it cites."""
        record_id = SourceKey(source=SOURCE, key=record).record_id
        archive = Archive(self.root / "archive")
        return {
            row["field_id"]: (
                row["original_value"],
                archive.metadata(row["fetch_id"]).batch.run_id,
            )
            for row in claims(self.engine)
            if row["record_id"] == record_id
        }

    def values(self, record: str, field_id: str) -> dict[str | None, str]:
        """The run whose capture each claim of a field cites, by the original value."""
        record_id = SourceKey(source=SOURCE, key=record).record_id
        archive = Archive(self.root / "archive")
        return {
            row["original_value"]: archive.metadata(row["fetch_id"]).batch.run_id
            for row in claims(self.engine)
            if (row["record_id"], row["field_id"]) == (record_id, field_id)
        }

    def owner(self, record: str) -> str:
        found = (
            Journal(self.profile.data_dir).state().link_owner(SourceKey(source=SOURCE, key=record))
        )
        assert found is not None
        return found

    def change(self, value: Change) -> None:
        """A person changes an identity."""
        at = datetime.now(UTC)
        details = ReviewDetails(
            request_id=at.isoformat(), performed_at=at, reason="Fixture", evidence="archive:r"
        )
        journal = Journal(self.profile.data_dir)
        with self.engine.begin() as connection:
            lifecycle.submit(connection, journal, value, details, lambda: REVIEWER, lambda: at)

    def journal(self) -> bytes:
        return Journal(self.profile.data_dir).path.read_bytes()

    def ledger(self) -> bytes:
        return (self.profile.data_dir / "exchange" / INSTANCE / "ledger-v1.jsonl").read_bytes()

    def rebuilds_give_the_same(self) -> None:
        live = signature(self.engine)
        files = self.journal(), self.ledger()
        for _ in range(2):
            rebuild_all(self.engine, self.profile.data_dir)
            assert signature(self.engine) == live
            assert (self.journal(), self.ledger()) == files


@pytest.fixture(params=["full", "cursor"])
def instance(
    request: pytest.FixtureRequest,
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Instance:
    monkeypatch.setattr(operations, "engine_from_env", lambda role="reader": import_engine)
    if request.param == "cursor":
        for resource in ("supplier_part", "parameter"):
            for item in instance_site.objects[resource]:
                item["updated"] = f"2026-12-{item['pk']:02d} 09:00"
        instance_profile.config["cursor"] = {
            "strategy": "updated_since",
            "field": "updated",
            "overlap_seconds": 3600,
            "backfill_namespace": "history",
        }
        instance_profile.save()
    return Instance(import_engine, instance_profile, instance_site, caplog, tmp_path)
