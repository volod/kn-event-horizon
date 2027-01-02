"""`kn source run` against the seeded InvenTree test stack over verified HTTPS."""

import os
from collections import Counter
from pathlib import Path

import pytest
import sqlalchemy as sa

from kn.contracts.sqlalchemy import metadata
from kn.interchange.inventree import session
from kn.interchange.inventree.client import Client
from kn.interchange.inventree.crosswalks import Crosswalk
from kn.interchange.inventree.imports import classify as classify_mod
from kn.interchange.inventree.imports.native import CATEGORIES, TAGS, concept_id
from kn.interchange.ledger.model import Binding, Provenance
from kn.interchange.load import load
from kn.interchange.sync.session import Session
from kn.semantic.structure import semantic_contract
from tests.integration.harness import ROOT
from tests.integration.test_inventree_import import EXPECTED_OBJECTS
from tests.interchange.inventree.import_support import (  # noqa: F401
    INSTANCE,
    SOURCE,
    ProfileFile,
    claims,
    current_ledger,
    import_engine,
    objects,
    rebuild_all,
    rows,
    run,
    signature,
    stage_instance,
)
from tests.interchange.inventree.test_test_stack import _endpoint, _profile
from tests.sample_keys import sample_key

pytestmark = pytest.mark.inventree
VARIABLES = ("URL", "CA_FILE", "TOKEN_FILE")


def _native_state(engine: sa.Engine, profile: ProfileFile) -> dict[str, object]:
    labels = {
        str(row["term_id"]): str(row["label"])
        for row in rows(engine, sa.select(metadata(semantic_contract()).tables["semantic.labels"]))
    }
    parts = {
        row.counterpart_key: row.kn_id
        for row in current_ledger(profile).bindings
        if row.resource == "part"
    }
    offers = {
        row.counterpart_key: row.kn_id
        for row in current_ledger(profile).bindings
        if row.resource == "supplier_part"
    }
    tags = {
        (row["entity_id"], row["concept_id"], row["method"])
        for row in rows(
            engine, sa.select(metadata(semantic_contract()).tables["semantic.entity_tags"])
        )
    }
    return {
        "resistors": labels[concept_id(SOURCE, CATEGORIES, "3")],
        "capacitors": labels[concept_id(SOURCE, CATEGORIES, "4")],
        "part_tag": (parts["1"], concept_id(SOURCE, TAGS, "1"), "InvenTree tag") in tags,
        "offer_tag": (offers["1"], concept_id(SOURCE, TAGS, "2"), "InvenTree tag") in tags,
        "classified": any(method == "reviewed analyst crosswalk" for _, _, method in tags),
    }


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


def _further_pages(profile: ProfileFile) -> int:
    """The requests for lists of more than one page. Each run of the live write tests leaves objects
    on the stack, and its accounts may not delete them."""
    size = profile.config["access"]["pagination"]["page_size"]
    stack = {name: os.environ[f"KN_TEST_INVENTREE_{name}"] for name in VARIABLES}
    with Client(_endpoint(stack, "TOKEN_FILE")) as client:
        counts = [client.count(item.endpoint, **item.query) for item in _profile().resources]
    return sum(max(count - 1, 0) // size for count in counts)


def test_the_live_catalogue_imports_repeats_and_rebuilds(
    import_engine: sa.Engine,  # noqa: F811
    instance_profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pages = _further_pages(instance_profile)
    first = run(instance_profile, caplog)
    assert (first["status"], first["claim_count"]) == ("success", 130)
    assert first["requests_used"] == 33 + pages
    assert Counter(objects(import_engine).values()) == EXPECTED_OBJECTS
    native = _native_state(import_engine, instance_profile)
    assert native == {
        "resistors": "Resistors",
        "capacitors": "Capacitors",
        "part_tag": True,
        "offer_tag": True,
        "classified": False,
    }
    expected = signature(import_engine)
    second = run(instance_profile, caplog)
    assert (second["status"], second["requests_used"]) == ("not_modified", 12 + 7 + pages)

    with monkeypatch.context() as offline:
        offline.delattr(session.httpx, "HTTPTransport")
        rebuild_all(import_engine, instance_profile.data_dir)
    assert signature(import_engine) == expected
    assert _native_state(import_engine, instance_profile) == native


def test_the_live_reviewed_crosswalk_classifies_after_rebuild(
    import_engine: sa.Engine,  # noqa: F811
    instance_profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run(instance_profile, caplog)
    mapping = Crosswalk(
        instance=INSTANCE,
        pathstring="KN Seed/Passives/Resistors",
        target_id="microelectronics.product_v1.X",
        method="reviewed seed catalogue crosswalk",
        review_reference="0119",
    )
    monkeypatch.setattr(classify_mod, "load_crosswalks", lambda _root, _instance: (mapping,))
    with monkeypatch.context() as offline:
        offline.delattr(session.httpx, "HTTPTransport")
        rebuild_all(import_engine, instance_profile.data_dir)
    parts = {
        row.counterpart_key: row.kn_id
        for row in current_ledger(instance_profile).bindings
        if row.resource == "part"
    }
    tags = rows(
        import_engine, sa.select(metadata(semantic_contract()).tables["semantic.entity_tags"])
    )
    classified = {
        row["entity_id"]
        for row in tags
        if row["concept_id"] == mapping.target_id and row["method"] == "reviewed analyst crosswalk"
    }
    assert classified == {parts["1"]}
    assert parts["2"] not in classified
    first = {(row["record_id"], row["entity_id"], row["concept_id"]) for row in tags}
    with monkeypatch.context() as offline:
        offline.delattr(session.httpx, "HTTPTransport")
        rebuild_all(import_engine, instance_profile.data_dir)
    again = {
        (row["record_id"], row["entity_id"], row["concept_id"])
        for row in rows(
            import_engine, sa.select(metadata(semantic_contract()).tables["semantic.entity_tags"])
        )
    }
    assert again == first


def test_the_live_instance_confirms_a_missing_object(
    import_engine: sa.Engine,  # noqa: F811
    instance_profile: ProfileFile,
    caplog: pytest.LogCaptureFixture,
) -> None:
    run(instance_profile, caplog)
    first = current_ledger(instance_profile).bindings[0]
    provenance = Provenance(
        sample_key("claim"), "https://example.com/plan", first.bound_at, "owner_private", "1"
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
