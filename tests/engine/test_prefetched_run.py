"""A reviewed SATCOM profile and a second CSV dataset share one runner and archive."""

import json
import shutil
import socket
import sys
from collections.abc import Iterator
from io import BytesIO
from pathlib import Path
from secrets import token_hex
from types import SimpleNamespace
from zipfile import ZipFile

import pytest
import sqlalchemy as sa
import yaml
from psycopg import sql

from kn import operations
from kn.archive import Archive
from kn.contracts import load_contract
from kn.contracts.registry import registered_contracts
from kn.db.rebuild import rebuild
from kn.engine import runner
from kn.engine.packages import relational
from kn.engine.packages.files import PackageLimits
from kn.engine.packages.staging import PackageStaging
from kn.engine.packages.storage import FILES, IMPORTS, ROWS, dataset_table
from kn.sources.config import evidence as config_evidence
from tests.books.test_archive_load import invoke
from tests.engine.test_package_layout import FIXTURE, PACKAGE
from tests.integration.harness import IntegrationDatabase
from tests.sources.lifecycle_support import ROOT, stage_profile, stage_registry

SATCOM = "space:satcom"
GAUGES = "space:fixture-gauges"
SECOND_GAUGES = "space:fixture-gauges-2"
GAUGES_ENTRY = "kn.domains.space.fixture_gauges"


@pytest.fixture
def database(
    integration_database: IntegrationDatabase,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> Iterator[tuple[sa.Engine, dict[str, Path]]]:
    registry = stage_registry(tmp_path, monkeypatch)
    stage_profile(tmp_path)
    monkeypatch.setattr(config_evidence, "discover_project_root", lambda _: tmp_path)
    profiles = _profiles(registry, tmp_path)
    gauge_contract = load_contract(FIXTURE.parent / "gauges-contract.json")
    contracts = (*registered_contracts(), gauge_contract)
    monkeypatch.setattr(relational, "deployed_contracts", lambda: contracts)
    monkeypatch.setitem(
        sys.modules,
        GAUGES_ENTRY,
        SimpleNamespace(
            adapter=relational.csv_adapter(gauge_contract.contract_id, lambda: "fixture")
        ),
    )
    name = f"kn_packages_{token_hex(8)}"
    engine = sa.create_engine(
        "postgresql+psycopg://", creator=lambda: integration_database.connect(dbname=name)
    )
    monkeypatch.setattr(operations, "engine_from_env", lambda: engine)
    monkeypatch.setattr(runner, "engine_from_env", lambda: engine)
    monkeypatch.setenv("KN_ENVIRONMENT", "development")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", str(tmp_path / "archive"))
    monkeypatch.setenv("KN_RAW_INDEX_DIR", "")
    monkeypatch.setattr(operations, "registered_contracts", lambda: contracts)
    with integration_database.connect(autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            with engine.begin() as connection:
                rebuild(connection, contracts, data_dir=tmp_path)
            yield engine, profiles
        finally:
            engine.dispose()
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


def _profiles(registry: Path, root: Path) -> dict[str, Path]:
    satcom = yaml.safe_load((ROOT / "domains/space/sources/satcom.yaml").read_bytes())
    gauges = yaml.safe_load((ROOT / "tests/sources/fixtures/config/package.yaml").read_bytes())
    gauges["access"]["package"] = {**PACKAGE, "input": "staged"}
    gauges["parse"]["entry_point"] = f"{GAUGES_ENTRY}:adapter"
    gauges["parse"]["schema_fingerprint"] = load_contract(
        FIXTURE.parent / "gauges-contract.json"
    ).digest
    manifest = yaml.safe_load(registry.read_bytes())
    configs = {SATCOM: satcom, GAUGES: gauges, SECOND_GAUGES: gauges}
    for source_id, profile in configs.items():
        profile["identity"]["source_id"] = source_id
        profile["approval"] = {
            "state": "enabled",
            "approver": "fixture-approver",
            "reference": "fixture-enable",
        }
        profile["rights"] = {
            "permission": "granted",
            "reviewer": "fixture-approver",
            "terms_uri": "https://example.org/fixture-terms",
            "reviewed_at": "2026-12-05T00:00:00Z",
            "licence": "fixture",
            "export_policy": "owner_private",
            "retention_days": 3650,
        }
        profile["verification"] = {"fixtures": ["snapshot.json"], "test_report": "suite.xml"}
        name = f"{source_id.partition(':')[2]}.yaml"
        (root / name).write_text(yaml.safe_dump(profile), encoding="ascii")
        decision = {"source_id": source_id, "approver": "fixture-approver", "date": "2026-12-05"}
        manifest["registrations"].append(
            {
                **decision,
                "reference": "fixture-registration",
                "label": source_id,
                "priority": "P2",
                "cadence": "on demand",
            }
        )
        for state in ("investigating", "approved", "enabled"):
            manifest["decisions"].append(
                {
                    **decision,
                    "state": state,
                    "reference": "fixture-enable" if state == "enabled" else f"fixture-{state}",
                    **({"profile": name} if state == "enabled" else {}),
                }
            )
    registry.write_text(yaml.safe_dump(manifest), encoding="ascii")
    return {source: root / f"{source.partition(':')[2]}.yaml" for source in configs}


def _forbid_network(*args: object, **kwargs: object) -> None:
    raise AssertionError("prefetched source attempted network acquisition")


@pytest.mark.heavy
def test_packages_roundtrip_from_committed_blobs(
    database: tuple[sa.Engine, dict[str, Path]],
    source_package: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    engine, profiles = database
    monkeypatch.setattr(socket, "getaddrinfo", _forbid_network)
    monkeypatch.setenv("KN_SATCOM_SOURCE", str(source_package))
    monkeypatch.setenv("KN_FIXTURE_PACKAGE", str(FIXTURE))
    archive = Archive.configured()
    replies = {}
    for source_id, profile in profiles.items():
        if source_id != SATCOM:
            stage = PackageStaging(
                archive.root,
                "space",
                source_id.partition(":")[2],
                PackageLimits.from_profile(PACKAGE),
            )
            staged = stage.fetch(FIXTURE)
        run = invoke(caplog, "source", "run", str(profile))
        assert run["status"] == "success"
        assert run["archive_record_id"]
        if source_id != SATCOM:
            assert run["snapshot_identity"] == staged.manifest.snapshot
        assert invoke(caplog, "source", "run", str(profile))["status"] == "not_modified"
        replies[source_id] = run
    assert replies[GAUGES]["snapshot_identity"] == replies[SECOND_GAUGES]["snapshot_identity"]
    assert archive.verify()["captures"] == len(profiles)
    _verify_members(archive, replies[SATCOM]["archive_record_id"], source_package)
    _assert_previous_snapshot_is_unchanged(
        str(profiles[SATCOM]), source_package, archive, monkeypatch, caplog
    )
    with engine.connect() as connection:
        expected = _rows(connection)
    assert ("=1+2; literal", "1.200000000000000000") in expected["typed"]
    shutil.rmtree(source_package)
    shutil.rmtree(archive.root / "staging")
    for _ in range(2):
        invoke(caplog, "db", "rebuild")
        with engine.connect() as connection:
            assert _rows(connection) == expected
    for source_id, profile in profiles.items():
        run = invoke(
            caplog,
            "source",
            "replay",
            str(profile),
            "--archive-run-id",
            replies[source_id]["archive_run_id"],
        )
        assert run["status"] == "skipped"


def _assert_previous_snapshot_is_unchanged(
    profile: str,
    source: Path,
    archive: Archive,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    zipped = source.with_suffix(".zip")
    with ZipFile(zipped, "w") as output:
        for path in source.rglob("*"):
            if path.is_file():
                output.write(path, path.relative_to(source).as_posix())
    note = source / "source-note.txt"
    note.write_bytes(note.read_bytes() + b"Second supplied snapshot.\n")
    assert invoke(caplog, "source", "run", profile)["status"] == "success"
    monkeypatch.setenv("KN_SATCOM_SOURCE", str(zipped))
    assert invoke(caplog, "source", "run", profile)["status"] == "not_modified"
    assert archive.verify()["captures"] == 4
    zipped.unlink()


def _verify_members(archive: Archive, record_id: str, source: Path) -> None:
    payload = BytesIO()
    archive.replay(record_id, payload)
    with ZipFile(payload) as zipped:
        assert {name: zipped.read(name) for name in zipped.namelist()} == {
            path.relative_to(source).as_posix(): path.read_bytes()
            for path in source.rglob("*")
            if path.is_file()
        }


def _rows(connection: sa.Connection) -> dict[str, list[tuple[object, ...]]]:
    data = {}
    for name in (IMPORTS, FILES, ROWS):
        table = dataset_table(name)
        data[name] = [
            tuple(row) for row in connection.execute(sa.select(table).order_by(*table.primary_key))
        ]
    data["typed"] = [
        tuple(row)
        for row in connection.execute(
            sa.text(
                "SELECT label, CAST(height AS text) FROM space.gauges ORDER BY dataset_source_id, id"
            )
        )
    ]
    cells = [json.loads(row[-1]) for row in data[ROWS] if row[0] == GAUGES]
    assert {"id": "A", "label": "=1+2; literal", "height": "1.20"} in cells
    assert {"id": "B", "label": "", "height": "0"} in cells
    satcom = connection.execute(
        sa.text(
            "SELECT import_id, table_name, row_number, cells_json FROM space.satcom_rows "
            "ORDER BY import_id, table_name, row_number"
        )
    )
    assert [tuple(row) for row in satcom] == [row[1:] for row in data[ROWS] if row[0] == SATCOM]
    return data


def test_package_failures_leave_no_projection(
    database: tuple[sa.Engine, dict[str, Path]],
    source_package: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    engine, profiles = database
    profile = str(profiles[SATCOM])
    monkeypatch.setenv("KN_SATCOM_SOURCE", str(source_package))
    extra = source_package / "extra.txt"
    extra.write_text("unexpected\n", encoding="ascii")
    assert (
        invoke(caplog, "source", "run", profile, code=1)["error"]["reason"] == "unexpected_member"
    )
    extra.unlink()
    member = source_package / "reference_tables_enriched" / "sources.csv"
    content = member.read_bytes()
    member.unlink()
    assert invoke(caplog, "source", "run", profile, code=1)["error"]["reason"] == "missing_member"
    member.write_bytes(content)
    archive = Archive.configured()
    assert not (archive.root / "captures").exists()
    run = invoke(caplog, "source", "run", profile)
    assert run["status"] == "success"
    (blob,) = archive.root.glob("captures/**/*.blob")
    blob.write_bytes(blob.read_bytes()[:-1])
    assert invoke(caplog, "source", "run", profile, code=1)["error"]["code"] == "E_RAW_ARCHIVE"
    assert invoke(caplog, "db", "rebuild", code=1)["error"]["code"] == "E_RAW_ARCHIVE"
    with engine.connect() as connection:
        table = dataset_table(IMPORTS)
        assert connection.scalar(sa.select(sa.func.count()).select_from(table)) == 1
