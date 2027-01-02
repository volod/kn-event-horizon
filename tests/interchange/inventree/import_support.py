"""An enabled instance profile, its catalogue entry and a disposable database for import tests."""

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
import yaml

from kn.cli import main
from kn.contracts.document import read_document
from kn.contracts.sqlalchemy import metadata
from kn.db.rebuild import rebuild
from kn.engine import runner
from kn.evidence import ranking
from kn.evidence.store import evidence_tables
from kn.identity.store import contract as identity_contract
from kn.interchange.ledger.model import LedgerRows
from kn.interchange.sync.fold import fold
from kn.interchange.sync.journal import Journal
from kn.semantic.classification import tag_table
from kn.sources.ranks import Override
from tests.integration.harness import ROOT
from tests.interchange.inventree.instance_site import TOKEN, InstanceSite
from tests.sources.lifecycle_support import EVIDENCE, stage_project_root, stage_registry

INSTANCE = "inventree-test"
SOURCE = f"microelectronics:{INSTANCE}"
VENDOR = "microelectronics:C01"
SITE = "https://inventree-test.localhost:28443"
_REVIEW = {"approver": "fixture-approver", "date": "2026-12-01"}
RANKS = ranking.RankTable(
    (
        Override(source_id=SOURCE, rank="owner_entered"),
        Override(source_id=VENDOR, rank="first_party"),
    )
)


@dataclass
class ProfileFile:
    path: Path
    config: dict[str, Any]
    data_dir: Path

    def save(self) -> None:
        self.path.write_text(yaml.safe_dump(self.config), encoding="ascii")

    def report(self, run_id: str) -> dict[str, Any]:
        path = self.data_dir / "exchange" / INSTANCE / run_id / "report.json"
        found: dict[str, Any] = json.loads(path.read_text(encoding="ascii"))
        return found


def enabled_config(url: str = SITE) -> dict[str, Any]:
    """The template of an instance profile after its owner enabled it."""
    config = read_document(ROOT / "docs/guide/templates/inventree-instance.yaml")
    config["identity"]["source_id"] = SOURCE
    access = config["access"]
    access["endpoints"] = [f"{url}/api/"]
    access["allowed_hosts"] = ["inventree-test.localhost"]
    access["rate_limit"] = {"requests": 1000, "per_seconds": 1}
    del access["adapter"]["ca_sha256"]
    config["rights"] = {
        "terms_uri": "https://inventree-test.localhost/terms",
        "reviewer": "fixture-reviewer",
        "reviewed_at": "2026-12-01T00:00:00Z",
        "licence": "owner-private",
        "permission": "granted",
        "export_policy": "owner_private",
        "retention_days": 365,
    }
    config["approval"] = {
        "state": "enabled",
        "approver": _REVIEW["approver"],
        "reference": "fixture-enable",
    }
    config["verification"] = {"fixtures": ["fixture.json"], "test_report": "suite.xml"}
    return config


def stage_instance(root: Path, monkeypatch: pytest.MonkeyPatch, url: str = SITE) -> ProfileFile:
    """The profile with its evidence, its enabled catalogue entry and its source rank."""
    stage_project_root(root)
    (root / "fixture.json").write_text("{}\n", encoding="ascii")
    (root / "suite.xml").write_text(EVIDENCE, encoding="ascii")
    profile = ProfileFile(root / f"{INSTANCE}.yaml", enabled_config(url), root / "data")
    profile.save()
    space = stage_registry(root, monkeypatch)
    space.write_text(yaml.safe_dump(_lifecycle([], [])), encoding="ascii")
    decisions = [
        {"source_id": SOURCE, "state": state, "reference": f"fixture-{name}", **_REVIEW}
        for state, name in (
            ("investigating", "investigate"),
            ("approved", "approve"),
            ("enabled", "enable"),
        )
    ]
    decisions[-1]["profile"] = profile.path.name
    registration = {
        "source_id": SOURCE,
        "label": "Scripted InvenTree",
        "priority": "P2",
        "cadence": "on demand",
        "reference": "fixture-register",
        **_REVIEW,
    }
    space.with_name("microelectronics-lifecycle.yaml").write_text(
        yaml.safe_dump(_lifecycle([registration], decisions)), encoding="ascii"
    )
    monkeypatch.setattr(ranking.RankTable, "read", classmethod(lambda _cls: RANKS))
    monkeypatch.setenv("KN_ENVIRONMENT", "development")
    monkeypatch.setenv("DATA_DIR", str(profile.data_dir))
    monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", str(root / "archive"))
    monkeypatch.setenv("KN_RAW_INDEX_DIR", "")
    return profile


def _lifecycle(registrations: list[Any], decisions: list[Any]) -> dict[str, Any]:
    return {
        "format": "kn.source-catalogue.lifecycle.v1",
        "registrations": registrations,
        "decisions": decisions,
    }


def access_variables(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """How this host reaches the scripted instance: the profile's URL and a token file."""
    token = root / "token"
    token.write_text(TOKEN + "\n", encoding="ascii")
    token.chmod(0o600)
    for name in ("URL", "CA_FILE", "CA_SHA256"):
        monkeypatch.delenv(f"KN_INVENTREE_{name}", raising=False)
    monkeypatch.setenv("KN_INVENTREE_TOKEN_FILE", str(token))


@pytest.fixture
def instance_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ProfileFile:
    profile = stage_instance(tmp_path, monkeypatch)
    access_variables(tmp_path, monkeypatch)
    return profile


@pytest.fixture
def instance_site(monkeypatch: pytest.MonkeyPatch) -> InstanceSite:
    site = InstanceSite()
    site.install(monkeypatch)
    return site


@pytest.fixture
def import_engine(
    committed_engine: sa.Engine,
    instance_profile: ProfileFile,
    monkeypatch: pytest.MonkeyPatch,
) -> sa.Engine:
    """The database with the catalogue entry of the scripted instance."""
    monkeypatch.setattr(runner, "engine_from_env", lambda role="reader": committed_engine)
    rebuild_all(committed_engine, instance_profile.data_dir)
    return committed_engine


def rebuild_all(engine: sa.Engine, data_dir: Path) -> None:
    with engine.begin() as connection:
        rebuild(connection, data_dir=data_dir)


def run(
    profile: ProfileFile, caplog: pytest.LogCaptureFixture, *replay: str, exit_code: int = 0
) -> dict[str, Any]:
    caplog.set_level(logging.INFO, logger="kn.operator")
    action = "replay" if replay else "run"
    status = main(["--json", "source", action, str(profile.path), *replay])
    result: dict[str, Any] = json.loads(caplog.records[-1].message)
    assert status == exit_code, result
    return result


def current_ledger(profile: ProfileFile) -> LedgerRows:
    return fold(Journal(profile.data_dir, INSTANCE).read())


def rows(engine: sa.Engine, query: sa.Select[Any]) -> list[dict[str, Any]]:
    with engine.connect() as connection:
        return [dict(row) for row in connection.execute(query).mappings()]


def claims(engine: sa.Engine) -> list[dict[str, Any]]:
    """Every claim with the rights of its evidence."""
    tables = evidence_tables()
    claim, evidence = tables["claims"], tables["evidence_records"]
    query = (
        sa.select(claim, evidence.c.rights, evidence.c.locator)
        .join(evidence, claim.c.evidence_id == evidence.c.evidence_id)
        .order_by(claim.c.claim_key)
    )
    return rows(engine, query)


def facts(engine: sa.Engine, kn_id: str, field_id: str) -> list[dict[str, Any]]:
    """The versions of one canonical fact, oldest first."""
    table = evidence_tables()["canonical_facts"]
    query = (
        sa.select(table)
        .filter_by(kn_id=kn_id, field_id=field_id)
        .order_by(table.c.knowledge_from, table.c.fact_version_id)
    )
    return rows(engine, query)


def objects(engine: sa.Engine) -> dict[str, str]:
    """The class of every active KN object, or its classes with a comma between them."""
    tables = metadata(identity_contract()).tables
    table, classes = tables["identity.objects"], tables["identity.object_classes"]
    query = sa.select(classes).join(table, table.c.kn_id == classes.c.kn_id)
    query = query.where(table.c.state == "active", classes.c.ended_event.is_(None))
    found: dict[str, set[str]] = {}
    for row in rows(engine, query):
        found.setdefault(row["kn_id"], set()).add(row["entity_class"])
    return {kn_id: ",".join(sorted(classes)) for kn_id, classes in found.items()}


def signature(engine: sa.Engine) -> dict[str, Any]:
    """What a rebuild has to reproduce: objects, claims, canonical facts and entity tags."""
    table, tags = evidence_tables()["canonical_facts"], tag_table()
    return {
        "objects": objects(engine),
        "claims": claims(engine),
        "facts": rows(engine, sa.select(table).order_by(table.c.fact_version_id)),
        "tags": rows(engine, sa.select(tags).order_by(*tags.primary_key.columns)),
    }
