"""An instance import before and after an expiry, an ended source rule and a purge."""

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa

from kn import operations
from kn.archive import Archive
from kn.archive.model import deletion_scope
from kn.cli import main
from kn.identity.journal import Journal
from tests.interchange.inventree.import_support import (
    SOURCE,
    ProfileFile,
    claims,
    rebuild_all,
    run,
    signature,
)
from tests.interchange.inventree.instance_site import InstanceSite

SCOPE = deletion_scope(SOURCE)
PURGE = {"purge_scopes": [SCOPE]}
CLAIMS = 130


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

    def rebuilds_give_the_same(self) -> None:
        live = signature(self.engine)
        path = Journal(self.profile.data_dir).path
        ledger = self.profile.data_dir / "exchange" / "inventree-test" / "ledger-v1.jsonl"
        files = path.read_bytes(), ledger.read_bytes()
        for _ in range(2):
            rebuild_all(self.engine, self.profile.data_dir)
            assert signature(self.engine) == live
            assert (path.read_bytes(), ledger.read_bytes()) == files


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


def test_a_new_import_of_expired_objects_restores_their_claims(instance: Instance) -> None:
    assert instance.run()["claim_count"] == CLAIMS
    before = {row["claim_key"] for row in claims(instance.engine)}
    instance.sweep(until=1)
    assert claims(instance.engine) == []
    again = instance.run()
    assert (again["status"], again["claim_count"]) == ("success", CLAIMS)
    assert instance.cited() == {again["run_id"]}
    after = claims(instance.engine)
    assert before.isdisjoint(row["claim_key"] for row in after)
    assert instance.run()["status"] == "not_modified"
    assert claims(instance.engine) == after
    instance.rebuilds_give_the_same()


def test_an_unchanged_import_keeps_the_claims_of_an_expired_one(instance: Instance) -> None:
    instance.run()
    unchanged = instance.run()
    assert unchanged["status"] == "not_modified"
    instance.sweep(until=1)
    kept = claims(instance.engine)
    if instance.profile.config["cursor"]["strategy"] == "snapshot_hash":
        assert len(kept) == CLAIMS
    assert instance.cited() == {unchanged["run_id"]}
    assert instance.sweep(until=1)["copies_loaded"] == 0
    instance.rebuilds_give_the_same()
    # An update cursor left out what did not change, so the next import lists it in full.
    instance.run()
    assert len(claims(instance.engine)) == CLAIMS
    assert instance.run()["status"] == "not_modified"
    instance.rebuilds_give_the_same()


def test_a_changed_object_after_an_expiry_leaves_the_others_complete(instance: Instance) -> None:
    instance.run()
    before = {(row["kn_id"], row["field_id"]) for row in claims(instance.engine)}
    changed = instance.site.one("supplier_part", 2)
    changed.update(packaging="Tape and reel", updated="2026-12-10 10:00")
    instance.run()
    instance.sweep(until=1)
    instance.rebuilds_give_the_same()
    instance.run()
    held = {(row["kn_id"], row["field_id"]) for row in claims(instance.engine)}
    # The offer has a new variant. No kept capture states the packaging that the old one had.
    lost = before - held
    assert len({kn_id for kn_id, _ in lost}) == 1
    assert {field_id for _, field_id in lost} == {"variant.part", "variant.packaging"}
    assert instance.run()["status"] == "not_modified"
    instance.rebuilds_give_the_same()


def test_an_ended_instance_is_not_read_until_its_rule_ends(instance: Instance) -> None:
    instance.run()
    instance.sweep(policy={"sources": {SOURCE: {"retention_days": 0}}})
    requests = len(instance.site.requests)
    refused = run(instance.profile, instance.caplog, exit_code=1)["error"]
    assert (refused["code"], refused["rule"]) == ("E_SOURCE_CONFIG", "retentionEnded")
    assert len(instance.site.requests) == requests and claims(instance.engine) == []
    instance.sweep(policy={})
    assert instance.run()["claim_count"] == CLAIMS
    instance.rebuilds_give_the_same()


def test_purged_objects_stay_out_until_a_rule_admits_them(instance: Instance) -> None:
    instance.run()
    instance.sweep(until=1, policy=PURGE)
    for _ in range(2):
        result = instance.run()
        assert (result["status"], result["claim_count"]) == ("partial", 0)
        assert result["quality"]["conditions"] == ["content_purged"]
        assert claims(instance.engine) == []
    assert main(["source", "run", str(instance.profile.path)]) == 0
    assert "purged content stays out" in instance.caplog.messages[-1]
    instance.rebuilds_give_the_same()
    since = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    instance.sweep(policy={"readmit": {SCOPE: since}})
    again = instance.run()
    assert (again["status"], again["claim_count"]) == ("success", CLAIMS)
    assert instance.cited() == {again["run_id"]}
    assert instance.run()["status"] == "not_modified"
    instance.rebuilds_give_the_same()
