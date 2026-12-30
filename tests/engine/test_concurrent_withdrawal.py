"""A run does not load a capture that a sweep withdrew after the run had read it."""

from pathlib import Path

import pytest
import sqlalchemy as sa

from kn.archive import Archive
from kn.engine import snapshot
from kn.engine.packages import runner as packages
from kn.engine.packages.files import PackageLimits
from kn.engine.packages.staging import PackageStaging
from kn.engine.packages.storage import IMPORTS, dataset_table
from kn.engine.state import BATCHES, state_table
from kn.evidence.store import evidence_tables
from kn.interchange.inventree.imports import apply
from tests.books.conftest import invoke as run_package
from tests.engine.conftest import ProfileFile, Site
from tests.engine.test_package_layout import FIXTURE, PACKAGE
from tests.engine.test_prefetched_run import GAUGES
from tests.engine.test_prefetched_run import database as database
from tests.engine.test_snapshot import invoke, rows
from tests.engine.withdrawal_race import (
    Withdraw,
    end_source,
    expire_all,
    lift_rules,
    withdraw_before_load,
)
from tests.interchange.inventree import import_support as inventree
from tests.interchange.inventree.import_support import import_engine as import_engine
from tests.interchange.inventree.import_support import instance_profile as instance_profile
from tests.interchange.inventree.import_support import instance_site as instance_site
from tests.interchange.inventree.instance_site import InstanceSite
from tests.sources.lifecycle_support import SOURCE

EXPIRED, RULED = ("failed", "integrity_lost"), ("blocked", "permission_denied")
RACES = pytest.mark.parametrize("ended", [False, True], ids=["expired", "rule"])


def _race(ended: bool, source: str) -> tuple[Withdraw, tuple[str, str]]:
    """The sweep that overtakes the load, and what the run reports."""
    return (end_source(source), RULED) if ended else (expire_all, EXPIRED)


def _claims(engine: sa.Engine) -> list[dict[str, object]]:
    return rows(engine, evidence_tables()["claims"])


@RACES
def test_a_snapshot_withdrawn_before_its_load_is_refused(
    engine: sa.Engine,
    site: Site,
    profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    ended: bool,
) -> None:
    withdraw, outcome = _race(ended, SOURCE)
    withdraw_before_load(monkeypatch, snapshot, withdraw)
    refused = invoke(profile, caplog, exit_code=1)
    assert (refused["status"], refused["error_code"]) == outcome
    assert _claims(engine) == rows(engine, state_table(BATCHES)) == []
    lift_rules(Archive.configured())
    assert invoke(profile, caplog)["status"] == "success"
    assert _claims(engine)


@RACES
def test_a_package_withdrawn_before_its_load_is_refused(
    database: tuple[sa.Engine, dict[str, Path]],
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    ended: bool,
) -> None:
    engine, profiles = database
    monkeypatch.setenv("KN_FIXTURE_PACKAGE", str(FIXTURE))
    limits = PackageLimits.from_profile(PACKAGE)
    PackageStaging(Archive.configured().root, *GAUGES.split(":"), limits).fetch(FIXTURE)
    withdraw, outcome = _race(ended, GAUGES)
    withdraw_before_load(monkeypatch, packages, withdraw)
    refused = run_package(caplog, "source", "run", str(profiles[GAUGES]), code=1)
    assert (refused["status"], refused["error_code"]) == outcome
    assert rows(engine, dataset_table(IMPORTS)) == rows(engine, state_table(BATCHES)) == []
    lift_rules(Archive.configured())
    assert run_package(caplog, "source", "run", str(profiles[GAUGES]))["status"] == "success"
    assert len(rows(engine, dataset_table(IMPORTS))) == 1


@RACES
def test_an_import_withdrawn_before_its_load_is_refused(
    import_engine: sa.Engine,
    instance_profile: inventree.ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    ended: bool,
) -> None:
    withdraw, outcome = _race(ended, inventree.SOURCE)
    withdraw_before_load(monkeypatch, apply, withdraw)
    refused = inventree.run(instance_profile, caplog, exit_code=1)
    assert (refused["status"], refused["error_code"]) == outcome
    assert _claims(import_engine) == rows(import_engine, state_table(BATCHES)) == []
    assert inventree.current_ledger(instance_profile).bindings == ()
    lift_rules(Archive.configured())
    assert inventree.run(instance_profile, caplog)["claim_count"] == len(_claims(import_engine)) > 0
