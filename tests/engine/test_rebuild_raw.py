"""Run the development rebuild over HTTP, curated WARC and prefetched package fixtures."""

import json
import shutil
import socket
from copy import deepcopy
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

import pytest
import sqlalchemy as sa

from kn import operations
from kn.archive import Archive
from kn.archive.model import ArchiveError
from kn.cli import main
from kn.contracts.document import read_document
from kn.contracts.registry import registered_contracts
from kn.contracts.sqlalchemy import deployment_metadata
from kn.domains.space.satcom.package import read_package
from kn.engine import runner
from kn.engine.state import ATTEMPTS, state_table
from kn.evidence.ranking import RankTable
from kn.evidence.store import evidence_tables
from kn.identity.journal import Journal as IdentityJournal
from kn.review.fact_scope import applied
from kn.review.facts import refresh
from kn.review.journal import Journal
from kn.review.model import Decision
from kn.review.queue import items
from kn.review.queue_store import submit
from kn.review.targets import ContractResolver
from kn.sources.ranks import Override
from tests.engine.conftest import ROOT, ProfileFile, Site
from tests.engine.test_curated_run import configure_curated
from tests.engine.test_mapped_run import MASS, policy_contract
from tests.engine.test_snapshot import forbid_network, invoke, rows
from tests.integration.ingestion_fixtures import fixture_dataset_blob
from tests.integration.review_fixtures import SATCOM, approve
from tests.integration.test_review_queue import ACTOR, request
from tests.sources.lifecycle_support import SOURCE, stage_project_root


@pytest.fixture
def rebuild_command(engine: sa.Engine, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    monkeypatch.setattr(operations, "engine_from_env", lambda role="reader": engine)
    return ["--json", "db", "rebuild"]


def test_rebuild_from_the_fixture_archive_with_and_without_the_ledger(
    engine: sa.Engine,
    engine_registry: Path,
    profile: ProfileFile,
    site: Site,
    source_package: Path,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    rebuild_command: list[str],
) -> None:
    first_run = invoke(profile, caplog)
    body = json.loads(site.body)
    body["records"][0]["name"] = "Updated survey instrument"
    site.body = json.dumps(body).encode("ascii")
    assert invoke(profile, caplog)["checkpoint_revision"] == 2
    direct = _direct_reviews(engine, tmp_path)
    queued = _run_curated(engine, profile, caplog, tmp_path, monkeypatch)
    _stage_package(engine_registry, source_package)
    index = tmp_path / "index"
    monkeypatch.setenv("KN_RAW_INDEX_DIR", str(index))
    withdrawn = _withdraw_http(first_run["run_id"], caplog)
    assert main(["--json", "raw", "reindex"]) == 0
    assert json.loads(caplog.records[-1].message)["published_retained"] == 5
    with pytest.raises(ArchiveError, match="capture_tombstoned"):
        Archive.configured().replay(withdrawn, None)

    previous = site.requests
    with monkeypatch.context() as offline:
        offline.setattr("kn.engine.http.network.address_for", forbid_network)
        offline.setattr(socket, "getaddrinfo", forbid_network)
        offline.setattr(socket.socket, "connect", forbid_network)
        offline.setattr(socket.socket, "connect_ex", forbid_network)
        before = _assert_rebuild(engine, rebuild_command, caplog, direct, queued)
        shutil.rmtree(index)
        after = _assert_rebuild(engine, rebuild_command, caplog, direct, queued)
    assert before == after
    assert site.requests == previous and not index.exists()
    for name, hashes in (("with-ledger", before), ("no-ledger", after)):
        (tmp_path / f"row-hashes-{name}.json").write_text(
            json.dumps(hashes, indent=2, sort_keys=True) + "\n", encoding="ascii"
        )

    outcome = invoke(profile, caplog)
    assert outcome["status"] == "success"
    assert all(row["status"] is not None for row in rows(engine, state_table(ATTEMPTS)))


def _direct_reviews(engine: sa.Engine, root: Path) -> dict[str, Decision]:
    resolver = ContractResolver.registered(registered_contracts())
    dataset = resolver.dataset("kn.core.evidence", "claims")
    table = dataset.table
    log = Journal(root, "space")
    with engine.begin() as connection:
        claim = (
            connection.execute(
                sa.select(table).where(table.c.value_text == "Updated survey instrument")
            )
            .mappings()
            .one()
        )
        old = (
            connection.execute(sa.select(table).where(table.c.claim_key == claim["supersedes"]))
            .mappings()
            .one()
        )
        result = {
            "applied": approve(connection, log, resolver, dataset.target(claim, "factual")),
            "orphan": approve(connection, log, resolver, dataset.target(old, "factual")),
        }
        connection.execute(
            table.update()
            .where(table.c.claim_key == claim["claim_key"])
            .values(value_text="Temporary review target")
        )
        changed = {**claim, "value_text": "Temporary review target"}
        result["stale"] = approve(connection, log, resolver, dataset.target(changed, "factual"))
        return result


def _run_curated(
    engine: sa.Engine,
    http_profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    root: Path,
    patch: pytest.MonkeyPatch,
) -> Decision:
    patch.chdir(root)
    stage_project_root(root)
    profile = configure_curated(
        ProfileFile(root / "curated.yaml", deepcopy(http_profile.config)), root
    )
    patch.setattr(runner, "deployed_contracts", policy_contract)
    patch.setattr("kn.engine.curated.runner.deployed_contracts", policy_contract)
    patch.setattr("kn.engine.retention.deployed_contracts", policy_contract)
    patch.setattr(
        "kn.db.rebuild.refresh",
        lambda connection, identity, contracts, **kwargs: refresh(
            connection, identity, policy_contract(), **kwargs
        ),
    )
    patch.setattr(
        RankTable,
        "read",
        lambda: RankTable(
            (
                Override(source_id=SOURCE, rank="owner_entered"),
                Override(source_id="space:row-4", rank="first_party", field_group=MASS),
                Override(source_id="space:row-5", rank="first_party"),
            )
        ),
    )
    assert invoke(profile, caplog)["status"] == "partial"
    resolver = ContractResolver.registered(registered_contracts())
    identity = IdentityJournal(root)
    with engine.begin() as connection:
        (item,) = items(connection, resolver, identity).values()
        review = request(item, item.candidates[0], at=datetime.now(UTC))
        decision = submit(
            connection, root, "space", resolver, review, lambda: ACTOR, lambda: review.performed_at
        )
        refresh(connection, identity, policy_contract())
    shutil.rmtree(root / "domains")
    profile.path.unlink()
    return decision


def _stage_package(engine_registry: Path, source_package: Path) -> None:
    reviewed = read_document(ROOT / "src/kn/sources/resources/space-lifecycle.yaml")
    registry = read_document(engine_registry)
    registry["registrations"].extend(reviewed["registrations"])
    engine_registry.write_text(json.dumps(registry), encoding="ascii")
    satcom = next(contract for contract in registered_contracts() if contract.contract_id == SATCOM)
    fixture_dataset_blob(Archive.configured(), read_package(source_package, satcom))
    shutil.rmtree(source_package)


def _withdraw_http(run_id: str, caplog: pytest.LogCaptureFixture) -> str:
    (capture,) = [
        item for item in Archive.configured().iter_metadata() if item.batch.run_id == run_id
    ]
    assert capture.retention.expires_at is not None
    assert (
        main(
            ["--json", "raw", "enforce-retention", "--at", capture.retention.expires_at.isoformat()]
        )
        == 0
    )
    assert json.loads(caplog.records[-1].message)["withdrawn"] == [capture.record_id]
    return capture.record_id


def _assert_rebuild(
    engine: sa.Engine,
    command: list[str],
    caplog: pytest.LogCaptureFixture,
    direct: dict[str, Decision],
    queued: Decision,
) -> dict[str, list[str]]:
    assert main(command) == 0
    report = Path(json.loads(caplog.records[-1].message)["verification_replay"])
    entries = {row["target_id"]: row for row in json.loads(report.read_text(encoding="ascii"))}
    for state, event in direct.items():
        assert entries[event.target.target_id]["state"] == state
    assert entries[queued.target.target_id]["decision_id"] == queued.decision_id
    with engine.connect() as connection:
        assert set(applied(connection)) == {direct["applied"], queued}
        facts = evidence_tables()["canonical_facts"]
        current = sa.select(facts.c.verification_state, facts.c.claim_key).where(
            facts.c.field_id == MASS, facts.c.knowledge_to.is_(None)
        )
        assert connection.execute(current).one() == ("verified", queued.queue.selected)
        hashes = _row_hashes(connection)
    assert hashes["evidence.canonical_facts"]
    assert hashes["evidence.review_decisions"]
    assert hashes["system.dataset_imports"]
    return hashes


def _row_hashes(connection: sa.Connection) -> dict[str, list[str]]:
    return {
        table.fullname: [
            sha256(row.encode("utf-8")).hexdigest()
            for row in connection.scalars(
                sa.select(sa.func.row_to_json(table.table_valued()).cast(sa.Text)).order_by(
                    *table.primary_key.columns
                )
            )
        ]
        for table in deployment_metadata(registered_contracts()).tables.values()
    }


def test_missing_historical_http_profile_refuses_and_operator_replay_restores_it(
    engine: sa.Engine,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    rebuild_command: list[str],
) -> None:
    run = invoke(profile, caplog)
    claims = rows(engine, evidence_tables()["claims"], "claim_key")
    archive = Archive.configured()
    (retained,) = (archive.root / "http-profiles").glob("*.json")
    retained.unlink()
    monkeypatch.setattr("kn.engine.http.network.address_for", forbid_network)
    assert main(rebuild_command) == 1
    assert (
        json.loads(caplog.records[-1].message)["error"]["reason"] == "http_replay_profile_missing"
    )
    assert rows(engine, evidence_tables()["claims"], "claim_key") == claims
    assert invoke(profile, caplog, "--archive-run-id", run["run_id"])["status"] == "skipped"
    assert main(rebuild_command) == 0
    assert rows(engine, evidence_tables()["claims"], "claim_key") == claims
