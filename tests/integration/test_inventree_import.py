"""The seeded InvenTree catalogue becomes KN evidence, repeats, replays and rebuilds."""

from collections import Counter
from pathlib import Path

import pytest
import sqlalchemy as sa

from kn.archive import Archive
from kn.contracts.registry import registered_contracts
from kn.engine import loader
from kn.engine.retention import enforce_retention
from kn.identity.journal import Journal
from kn.interchange.inventree.imports import load as import_load
from tests.archive.withdrawals import chosen
from tests.integration.undeclared_keys import undeclared_keys
from tests.interchange.inventree.import_support import (
    INSTANCE,
    SOURCE,
    ProfileFile,
    claims,
    current_ledger,
    objects,
    rebuild_all,
    run,
    signature,
)
from tests.interchange.inventree.instance_site import TOKEN, InstanceSite
from tests.organization_roles import ROLE

# Four companies, four parts, the packagings they are sold in, six offers and three documents.
EXPECTED_OBJECTS = {
    "core.organization": 4,
    "core.manufacturer_part": 4,
    "core.orderable_variant": 5,
    "core.supplier_offer": 6,
    "core.document_reference": 3,
}
NEVER_REQUESTED = ("contact", "address", "user", "order", "notes", "stock", "build", "audit")


def test_the_catalogue_becomes_objects_and_private_claims(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
) -> None:
    first = run(instance_profile, caplog)
    assert (first["status"], first["claim_count"], first["record_count"]) == ("success", 130, 37)
    assert Counter(objects(import_engine).values()) == EXPECTED_OBJECTS
    found = claims(import_engine)
    assert {row["rights"] for row in found} == {"owner_private"}
    (offer,) = {row["kn_id"] for row in found if row["value_text"] == "SSX-0001"}
    prices = {
        (row["conditions_json"], str(row["value_number"].normalize()))
        for row in found
        if (row["kn_id"], row["field_id"]) == (offer, "price.unit_price")
    }
    context = '{{"price.currency":"USD","price.customer_class":"account","price.quantity":"{}"}}'
    assert prices == {(context.format(1), "0.1"), (context.format(100), "0.02")}


def test_every_matched_object_is_bound_once(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
) -> None:
    assert run(instance_profile, caplog)["exchange"]["bound"] == 21
    bindings = current_ledger(instance_profile).bindings
    assert {row.status for row in bindings} == {"active"}
    assert Counter(row.resource for row in bindings) == {
        "company": 4,
        "manufacturer_part": 4,
        "part": 4,
        "supplier_part": 6,
        "attachment": 3,
    }
    keys = {
        name: {row.counterpart_key: row.kn_id for row in bindings if row.resource == name}
        for name in ("part", "manufacturer_part")
    }
    assert keys["part"] == keys["manufacturer_part"], "an internal part is its manufacturer part"


def test_a_second_run_claims_only_what_changed(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
) -> None:
    run(instance_profile, caplog)
    before, requests = signature(import_engine), len(instance_site.requests)
    # A stock total is no field that KN reads, and a list can come back in another order.
    instance_site.one("part", 1)["in_stock"] = 12.0
    instance_site.objects["supplier_price_break"].reverse()
    second = run(instance_profile, caplog)
    assert (second["status"], second["claim_count"]) == ("not_modified", 0)
    assert len(instance_site.requests) == requests + 12 + 7, "each bound one that can keep fields"
    instance_site.one("manufacturer_part", 2)["description"] = "Alpha 100n capacitor, X7R"
    third = run(instance_profile, caplog)
    assert (third["status"], third["claim_count"]) == ("success", 1)
    assert objects(import_engine) == before["objects"]
    assert len(current_ledger(instance_profile).bindings) == 21


def test_only_allowlisted_resources_are_requested(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
) -> None:
    customer = instance_site.add(
        "company", like=3, name="A private customer", is_supplier=False, is_customer=True
    )
    result = run(instance_profile, caplog)
    assert result["status"] == "success"
    assert result["exchange"]["skipped"] == {"customer_only": 1}
    paths = instance_site.paths()
    assert not [path for path in paths if any(name in path for name in NEVER_REQUESTED)]
    assert f"/api/metadata/company/{customer['pk']}/" not in paths
    assert {request.method for request in instance_site.requests} == {"GET"}
    assert "A private customer" not in {row["value_text"] for row in claims(import_engine)}
    report = instance_profile.report(result["run_id"])
    assert report["unmapped_fields"]["part"]["in_stock"] == "Not part of the adapter profile"
    assert "Preferences" in report["unmapped_fields"]["supplier_part"]["primary"]
    assert "private customer" not in str(report), "a report names objects by key"
    archived = b"".join(p.read_bytes() for p in (tmp_path / "archive").rglob("*") if p.is_file())
    assert TOKEN.encode() not in archived


@pytest.mark.heavy
def test_a_replay_and_a_rebuild_reproduce_the_import_without_a_network(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    run_id = run(instance_profile, caplog)["run_id"]
    instance_site.one("supplier_part", 1)["SKU"] = "SSX-0001-B"
    instance_site.delete("attachment", 3)
    run(instance_profile, caplog)
    expected = signature(import_engine)
    journal = Journal(instance_profile.data_dir).path.read_bytes()
    ledger = (instance_profile.data_dir / "exchange" / INSTANCE / "ledger-v1.jsonl").read_bytes()

    def offline(_request: object) -> None:
        raise AssertionError("a replay never opens a connection")

    instance_site.before = offline  # type: ignore[assignment]
    assert run(instance_profile, caplog, "--archive-run-id", run_id)["status"] == "skipped"
    for _ in range(2):
        rebuild_all(import_engine, instance_profile.data_dir)
        assert signature(import_engine) == expected
    with import_engine.connect() as connection:
        assert undeclared_keys(connection, registered_contracts()) == set()
    assert Journal(instance_profile.data_dir).path.read_bytes() == journal
    path = instance_profile.data_dir / "exchange" / INSTANCE / "ledger-v1.jsonl"
    assert path.read_bytes() == ledger

    # A new installation that holds only the archive gets the same claims under its own KN IDs.
    other = tmp_path / "other"
    archive = tmp_path / "archive"
    monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", str(tmp_path / "empty"))
    rebuild_all(import_engine, other)
    monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", str(archive))
    replayed = run(instance_profile, caplog, "--archive-run-id", run_id, "--data-dir", str(other))
    assert (replayed["status"], replayed["claim_count"], replayed["requests_used"]) == (
        "success",
        130,
        0,
    )
    assert Counter(objects(import_engine).values()) == EXPECTED_OBJECTS


def test_an_interrupted_load_resumes_from_the_archive(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0
    track = loader.track

    def interrupted(*args: object, **options: object) -> object:
        nonlocal calls
        calls += 1
        if calls == 20:
            raise KeyboardInterrupt
        return track(*args, **options)  # type: ignore[arg-type]

    monkeypatch.setattr(loader, "track", interrupted)
    with pytest.raises(KeyboardInterrupt):
        run(instance_profile, caplog)
    monkeypatch.setattr(loader, "track", track)
    assert claims(import_engine) == []
    requests = len(instance_site.requests)
    resumed = run(instance_profile, caplog)
    assert (resumed["status"], resumed["attempt"], resumed["claim_count"]) == ("success", 2, 130)
    assert len(instance_site.requests) == requests, "the archived responses are the input"
    assert Counter(objects(import_engine).values()) == EXPECTED_OBJECTS
    assert len(current_ledger(instance_profile).bindings) == 21


@pytest.mark.heavy
def test_a_crash_before_the_ledger_append_loses_no_binding(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    record = import_load.ledger.record

    def interrupted(*_args: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(import_load.ledger, "record", interrupted)
    with pytest.raises(KeyboardInterrupt):
        run(instance_profile, caplog)
    assert current_ledger(instance_profile).bindings == ()
    monkeypatch.setattr(import_load.ledger, "record", record)
    # The rebuild finds no report, so it finishes the import instead of repeating a part of it.
    rebuild_all(import_engine, instance_profile.data_dir)
    assert len(current_ledger(instance_profile).bindings) == 21
    assert len(claims(import_engine)) == 130
    assert Counter(objects(import_engine).values()) == EXPECTED_OBJECTS


def test_every_response_is_archived_and_verifies(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
) -> None:
    run(instance_profile, caplog)
    archive = Archive(tmp_path / "archive")
    # The schema batch holds 2 responses; the import holds the other responses and a manifest.
    assert archive.verify()["captures"] == len(instance_site.requests) + 1
    kept = {item.batch.batch_id: item for item in archive.iter_metadata()}
    assert set(kept) == {"inventree-schema", "inventree-part-1-0001", "inventree-import"}
    assert {item.retention.access for item in kept.values()} == {"owner_private"}
    assert {item.batch.source_id for item in kept.values()} == {SOURCE}


@pytest.mark.heavy
def test_a_withdrawn_page_takes_only_its_own_claims(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
) -> None:
    run(instance_profile, caplog)
    before = claims(import_engine)
    archive = Archive(tmp_path / "archive")
    page = next(item for item in archive.iter_metadata() if item.key == "page.company.0001")
    with chosen(page.record_id), import_engine.begin() as connection:
        enforce_retention(connection, archive, instance_profile.data_dir, page.fetched_at, None)
    swept = claims(import_engine)
    rebuild_all(import_engine, instance_profile.data_dir)
    assert claims(import_engine) == swept
    kept = {row["claim_key"] for row in swept}
    lost = [row for row in before if row["claim_key"] not in kept]
    assert {row["field_id"] for row in lost} == {"organization.name", ROLE}
    assert len(lost) == 8
    assert Counter(objects(import_engine).values()) == EXPECTED_OBJECTS
