"""`kn source run` against the seeded InvenTree test stack over verified HTTPS."""

import os
from collections import Counter
from pathlib import Path

import pytest
import sqlalchemy as sa

from kn.interchange.inventree import session
from kn.interchange.ledger.model import Binding, Provenance
from kn.interchange.load import load
from kn.interchange.sync.session import Session
from tests.integration.harness import ROOT
from tests.integration.test_inventree_import import EXPECTED_OBJECTS
from tests.interchange.inventree.import_support import (  # noqa: F401
    INSTANCE,
    ProfileFile,
    claims,
    current_ledger,
    import_engine,
    objects,
    rebuild_all,
    run,
    signature,
    stage_instance,
)

pytestmark = pytest.mark.inventree
VARIABLES = ("URL", "CA_FILE", "TOKEN_FILE")


@pytest.fixture
def instance_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ProfileFile:
    """The live stack instead of the scripted one."""
    values = {name: os.environ.get(f"KN_TEST_INVENTREE_{name}", "") for name in VARIABLES}
    if not all(values.values()):
        pytest.skip("no InvenTree test stack; run make test-inventree")
    for name, value in values.items():
        monkeypatch.setenv(f"KN_INVENTREE_{name}", value)
    monkeypatch.delenv("KN_INVENTREE_CA_SHA256", raising=False)
    profile = stage_instance(tmp_path, monkeypatch, values["URL"])
    # InvenTree throttles one user at 60 requests a second.
    profile.config["access"]["rate_limit"] = {"requests": 40, "per_seconds": 1}
    profile.save()
    return profile


def test_the_live_catalogue_imports_repeats_and_rebuilds(
    import_engine: sa.Engine,  # noqa: F811
    instance_profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = run(instance_profile, caplog)
    assert (first["status"], first["claim_count"]) == ("success", 130)
    assert first["requests_used"] == 33
    assert Counter(objects(import_engine).values()) == EXPECTED_OBJECTS
    expected = signature(import_engine)
    second = run(instance_profile, caplog)
    assert (second["status"], second["requests_used"]) == ("not_modified", 12)

    with monkeypatch.context() as offline:
        offline.delattr(session.httpx, "HTTPTransport")
        rebuild_all(import_engine, instance_profile.data_dir)
    assert signature(import_engine) == expected


def test_the_live_instance_confirms_a_missing_object(
    import_engine: sa.Engine,  # noqa: F811
    instance_profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
) -> None:
    run(instance_profile, caplog)
    first = current_ledger(instance_profile).bindings[0]
    provenance = Provenance(
        "a" * 64, "https://example.com/plan", first.bound_at, "owner_private", "1"
    )
    part = next(row for row in claims(import_engine) if row["field_id"] == "variant.part")
    gone = Binding(
        counterpart_id=INSTANCE,
        resource="part",
        class_id="core.manufacturer_part",
        counterpart_key="999999",
        kn_id=part["kn_id"],
        binding_version="1",
        bound_at=first.bound_at,
        status="active",
        redirect_state="none",
        redirect_kn_id=None,
        ended_at=None,
        rights="owner_private",
        provenance=provenance,
    )
    Session(instance_profile.data_dir, INSTANCE, load(ROOT), provenance).bind(gone)
    result = run(instance_profile, caplog)
    assert result["exchange"]["counterpart_missing"] == ["part:999999"]


def test_another_ca_refuses_the_live_instance(
    import_engine: sa.Engine,  # noqa: F811
    instance_profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Without the stack's CA file the system's trust store decides, and it does not know that CA.
    monkeypatch.delenv("KN_INVENTREE_CA_FILE")
    result = run(instance_profile, caplog, exit_code=1)
    assert (result["error_code"], result["requests_used"]) == ("permission_denied", 1)
    assert claims(import_engine) == []
