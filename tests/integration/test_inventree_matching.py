"""How an import matches existing KN objects, and what it leaves to a person."""

import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa

from kn.cli import main
from kn.engine.profile import deployed_contracts
from kn.evidence.ranking import Audience
from kn.evidence.values import ObjectValue
from kn.identity.journal import Journal
from kn.interchange.export import command
from kn.interchange.export.evidenced import readable_attributes
from kn.interchange.export.model import ObjectSnapshot
from kn.interchange.package_files import read_frame
from kn.review.queue import items
from kn.review.queue_store import submit
from kn.review.targets import ContractResolver
from tests.integration.test_review_queue import ACTOR, request
from tests.interchange.inventree.import_support import (
    SOURCE,
    VENDOR,
    ProfileFile,
    claims,
    current_ledger,
    facts,
    objects,
    rebuild_all,
    run,
    signature,
)
from tests.interchange.inventree.instance_site import InstanceSite
from tests.interchange.inventree.planted import PUBLISHED, bind, text, vendor, write
from tests.organization_roles import MANUFACTURER, ROLE

ORGANIZATION, PART = "core.organization", "core.manufacturer_part"
DESCRIPTION = "part.description_short"

type Runner = Callable[..., dict[str, Any]]


@pytest.fixture
def imported(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
) -> Runner:
    return lambda *arguments, **options: run(instance_profile, caplog, *arguments, **options)


def _of(engine: sa.Engine, kn_id: str, field_id: str, source: str = SOURCE) -> list[Any]:
    return [
        row["value_text"]
        for row in sorted(claims(engine), key=lambda row: row["recorded_at"])
        if (row["kn_id"], row["field_id"], row["source_id"]) == (kn_id, field_id, source)
    ]


def _imported_claims(engine: sa.Engine) -> list[dict[str, Any]]:
    """The planted vendor source has no archive, so a rebuild restores only the import."""
    return [row for row in claims(engine) if row["source_id"] == SOURCE]


def test_export_after_a_scripted_import(
    import_engine: sa.Engine,
    imported: Runner,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert imported()["status"] == "success"
    with import_engine.connect() as connection:
        snapshot = command.read_snapshot(connection, "internal")
    monkeypatch.setattr(command, "engine_from_env", lambda: import_engine)
    assert main(["--json", "interchange", "export"]) == 0, caplog.records[-1].message
    path = json.loads(caplog.records[-1].message)["path"]
    assert main(["--json", "interchange", "validate", path]) == 0
    frame = read_frame(Path(path).read_bytes())
    records = [json.loads(line) for line in frame.lines()]
    found = {item["kn_id"]: item for item in records if "kn_id" in item}
    assert {key: item["class"] for key, item in found.items()} == objects(import_engine)
    for obj in snapshot.objects:
        record = found[obj.kn_id]
        assert record["identity_attributes"] == _latest(obj)
        assert {
            field["field_id"]: field.get("provenance", {}).get("claim_key")
            for field in record["fields"]
        } == {
            reading.field_id: (reading.provenance or {}).get("claim_key")
            for reading in obj.readings
        }
        assert "kn:" not in json.dumps(record["identifiers"]).lower()
    omitted = sum(
        len(obj.identifiers) - len(found[obj.kn_id]["identifiers"]) for obj in snapshot.objects
    )
    assert omitted > 0
    assert (
        sum(loss["count"] for loss in frame.loss_report["items"] if "identifier" in loss["reason"])
        == omitted
    )


def test_an_owner_value_wins_over_a_manufacturer_value_and_is_flagged(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    imported: Runner,
) -> None:
    maker = vendor(
        import_engine, instance_profile, ORGANIZATION, "org", {"organization.name": text("Alpha")}
    )
    # The vendor's MPN differs in case only, so the natural key finds its part.
    part = vendor(
        import_engine,
        instance_profile,
        PART,
        "part",
        {
            "part.manufacturer": ObjectValue(kn_id=maker),
            "part.mpn": text("sma-r0603-10k"),
            DESCRIPTION: text("Thick film chip resistor"),
        },
    )
    assert facts(import_engine, part, DESCRIPTION)[-1]["owner_override"] is False
    bind(instance_profile, "company", ORGANIZATION, "1", maker)
    result = imported()
    assert result["status"] == "success"
    assert sum(name == PART for name in objects(import_engine).values()) == 4
    assert _of(import_engine, part, DESCRIPTION) == ["Alpha 10k resistor"]
    latest = facts(import_engine, part, DESCRIPTION)[-1]
    chosen = next(row for row in claims(import_engine) if row["claim_key"] == latest["claim_key"])
    assert (chosen["source_id"], chosen["value_text"]) == (SOURCE, "Alpha 10k resistor")
    assert latest["owner_override"] is True
    # The first authoritative MPN holds. The owner's spelling differs only in case.
    assert _of(import_engine, part, "part.mpn", VENDOR) == ["sma-r0603-10k"]
    bound = {(row.resource, row.kn_id) for row in current_ledger(instance_profile).bindings}
    assert {("manufacturer_part", part), ("part", part), ("company", maker)} <= bound


def test_a_value_that_kn_wrote_is_no_claim_until_the_owner_changes_it(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    maker = vendor(
        import_engine, instance_profile, ORGANIZATION, "org", {"organization.name": text("Alpha")}
    )
    part = vendor(
        import_engine,
        instance_profile,
        PART,
        "part",
        {
            "part.manufacturer": ObjectValue(kn_id=maker),
            "part.mpn": text("SMA-R0603-10K"),
            DESCRIPTION: text("Alpha 10k  resistor"),
        },
    )
    company = bind(instance_profile, "company", ORGANIZATION, "1", maker)
    binding = bind(instance_profile, "manufacturer_part", PART, "1", part)
    write(instance_profile, company, ROLE, MANUFACTURER, PUBLISHED)
    write(instance_profile, binding, "part.manufacturer", maker, PUBLISHED)
    write(instance_profile, binding, "part.mpn", "SMA-R0603-10K", PUBLISHED)
    # InvenTree collapsed the blanks of the text that KN wrote.
    write(instance_profile, binding, DESCRIPTION, "Alpha 10k  resistor", PUBLISHED)

    first = imported()
    assert first["exchange"]["echoes"] == 4
    for field in (DESCRIPTION, "part.mpn", "part.manufacturer"):
        assert _of(import_engine, part, field) == []
    assert _of(import_engine, maker, ROLE) == []
    assert _of(import_engine, maker, "organization.name") == ["Seed Maker Alpha"]
    assert len(facts(import_engine, part, DESCRIPTION)) == 1

    item = instance_site.one("manufacturer_part", 1)
    written, item["description"] = item["description"], "10k, tested by the owner"
    assert imported()["claim_count"] == 1
    assert _of(import_engine, part, DESCRIPTION) == ["10k, tested by the owner"]
    assert facts(import_engine, part, DESCRIPTION)[-1]["owner_override"] is True
    # Setting the field back is the owner's change too: the earlier claim must not stand.
    item["description"] = written
    assert imported()["claim_count"] == 1
    assert _of(import_engine, part, DESCRIPTION)[-1] == written

    expected = _imported_claims(import_engine)
    rebuild_all(import_engine, instance_profile.data_dir)
    assert _imported_claims(import_engine) == expected


def test_a_deleted_part_marks_its_binding_and_deletes_nothing(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    imported()
    before = signature(import_engine)
    removed = instance_site.one("part", 2)
    instance_site.delete("part", 2)
    result = imported()
    assert result["exchange"]["counterpart_missing"] == ["part:2"]
    assert instance_site.paths()["/api/part/2/"] == 1, "the instance confirms that it is gone"
    after = signature(import_engine)
    assert (after["objects"], after["claims"]) == (before["objects"], before["claims"])
    rows = current_ledger(instance_profile)
    (lost,) = [row for row in rows.bindings if row.status != "active"]
    assert (lost.resource, lost.counterpart_key, lost.status) == (
        "part",
        "2",
        "counterpart_missing",
    )
    assert [(row.kind, row.resolved_at) for row in rows.conflicts] == [
        ("counterpart_missing", None)
    ]
    assert imported()["exchange"]["counterpart_missing"] == [], "it is reported once"
    rebuild_all(import_engine, instance_profile.data_dir)

    # A restored backup brings the object back under its key.
    instance_site.objects["part"].append(removed)
    assert imported()["status"] == "success"
    rows = current_ledger(instance_profile)
    (again,) = [
        row
        for row in rows.bindings
        if (row.resource, row.counterpart_key) == ("part", "2") and row.status == "active"
    ]
    assert (again.binding_version, again.kn_id) == ("2", lost.kn_id)
    assert all(row.resolved_at is not None for row in rows.conflicts)
    rebuild_all(import_engine, instance_profile.data_dir)
    assert objects(import_engine) == before["objects"]


def test_a_listing_that_skips_a_bound_object_does_not_lose_it(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    imported()
    hidden = instance_site.one("attachment", 1)
    real = instance_site._page

    def page(resource: str, request: Any) -> Any:
        if resource != "attachment":
            return real(resource, request)
        instance_site.objects["attachment"].remove(hidden)
        answer = real(resource, request)
        instance_site.objects["attachment"].insert(0, hidden)
        return answer

    instance_site._page = page  # type: ignore[method-assign]
    result = imported()
    assert (result["status"], result["claim_count"]) == ("not_modified", 0)
    assert {row.status for row in current_ledger(instance_profile).bindings} == {"active"}


def test_a_copied_part_is_a_conflict_and_changes_nothing(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    imported()
    bound = {
        (row.resource, row.counterpart_key): row.kn_id
        for row in current_ledger(instance_profile).bindings
    }
    before = signature(import_engine)
    copied = instance_site.add("manufacturer_part", like=1, MPN="SMA-R0603-11K")
    block = {"kn": {"kn_id": bound["manufacturer_part", "1"], "binding_version": "1"}}
    instance_site.metadata["manufacturer_part", copied["pk"]] = block
    # A person entered one part twice. It is the same KN object, with one binding.
    instance_site.add("manufacturer_part", like=4)
    for _ in range(2):
        result = imported()
        assert result["status"] == "partial"
        assert result["exchange"]["skipped"]["metadata_conflict"] == 1
        assert sorted(result["exchange"]["duplicates"]) == [
            "manufacturer_part:5",
            "manufacturer_part:6",
        ]
        assert objects(import_engine) == before["objects"]
        assert not [row for row in claims(import_engine) if row["value_text"] == "SMA-R0603-11K"]
    rows = current_ledger(instance_profile)
    assert sorted((row.counterpart_key, row.other_counterpart_key) for row in rows.conflicts) == [
        ("5", "1"),
        ("6", "4"),
    ]
    assert len(rows.bindings) == 23
    rebuild_all(import_engine, instance_profile.data_dir)
    instance_site.delete("manufacturer_part", 4)
    imported()
    active = {
        row.counterpart_key: row.kn_id
        for row in current_ledger(instance_profile).bindings
        if row.resource == "manufacturer_part" and row.status == "active"
    }
    assert active["6"] == bound["manufacturer_part", "4"], "the second object takes over"


def test_a_part_copy_with_a_bound_kn_id_and_no_manufacturer_part_is_a_conflict(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    imported()
    bound = {
        (row.resource, row.counterpart_key): row.kn_id
        for row in current_ledger(instance_profile).bindings
    }
    before = signature(import_engine)
    # A copy that carries the metadata but none of the manufacturer parts, as a data import makes.
    copied = instance_site.add("part", like=1, IPN="KN-COPY-0001", name="Copied part")
    block = {"kn": {"kn_id": bound["part", "1"], "binding_version": "1"}}
    instance_site.metadata["part", copied["pk"]] = block
    result = imported()
    assert result["status"] == "partial"
    assert result["exchange"]["duplicates"] == [f"part:{copied['pk']}"]
    assert objects(import_engine) == before["objects"]
    rows = current_ledger(instance_profile)
    assert [(row.counterpart_key, row.other_counterpart_key) for row in rows.conflicts] == [
        (str(copied["pk"]), "1")
    ]


def _latest(item: ObjectSnapshot) -> list[dict[str, Any]]:
    """The last statement of each identity attribute, by field."""
    stated = {found.value["field_id"]: found.value for found in item.attributes}
    return [stated[name] for name in sorted(stated)]


def _shown_name(engine: sa.Engine, kn_id: str) -> list[object]:
    """The name of a company that an export to its owner states."""
    with engine.connect() as connection:
        found = command.read_snapshot(connection, "internal").objects
    (company,) = (item for item in found if item.kn_id == kn_id)
    owner = Audience(rights=frozenset({"owner_private"}))
    named = readable_attributes(company.attributes, [("organization.name",)], owner)
    return [item.value["original"] for item in named.values()]


def test_a_name_match_waits_for_a_person_and_then_loads(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    known = vendor(
        import_engine,
        instance_profile,
        ORGANIZATION,
        "org",
        {"organization.name": text("Seed Maker Alpha Inc")},
    )
    first = imported()
    assert first["status"] == "partial"
    # The company waits. Its parts, and what belongs to them, wait for it.
    assert first["exchange"]["skipped"]["identity_review"] == 1
    assert first["exchange"]["loaded"]["company"] == 3
    journal = Journal(instance_profile.data_dir)
    reviews = [item for item in journal.state().matches.values() if item.decision == "review"]
    assert len(reviews) == 1
    assert imported()["status"] == "partial"
    reviews = [item for item in journal.state().matches.values() if item.decision == "review"]
    assert len(reviews) == 1, "an unanswered question is asked once"

    resolver = ContractResolver.registered(deployed_contracts())
    with import_engine.begin() as connection:
        (item,) = [
            found
            for found in items(connection, resolver, journal).values()
            if found.kind == "identity_match"
        ]
        review = request(item, known, at=datetime.now(UTC))
        submit(
            connection,
            instance_profile.data_dir,
            "microelectronics",
            resolver,
            review,
            lambda: ACTOR,
            lambda: datetime.now(UTC),
        )
    settled = imported()
    assert settled["status"] == "success"
    assert settled["exchange"]["loaded"]["manufacturer_part"] == 4
    assert _of(import_engine, known, "organization.name") == ["Seed Maker Alpha"]
    # The name leaves KN with the capture that the person was shown.
    assert _shown_name(import_engine, known) == ["Seed Maker Alpha"]
    expected, events = _imported_claims(import_engine), journal.path.read_bytes()
    rebuild_all(import_engine, instance_profile.data_dir)
    assert _imported_claims(import_engine) == expected
    assert journal.path.read_bytes() == events


def test_a_changed_mpn_asks_once_and_other_edits_do_not(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    imported()
    before = objects(import_engine)
    instance_site.one("supplier_part", 2)["packaging"] = "Tape and reel"
    edited = imported()
    # The variant with its part and packaging, then the packaging and the variant of the offer.
    assert (edited["status"], edited["claim_count"]) == ("success", 4)
    assert len(objects(import_engine)) == len(before) + 1

    instance_site.one("manufacturer_part", 1)["MPN"] = "SMA-R0603-10KX"
    for _ in range(2):
        changed = imported()
        # One object can now be another part. The internal part and the offers wait with it.
        assert changed["exchange"]["skipped"]["identity_review"] == 1
        assert "SMA-R0603-10KX" not in {row["value_text"] for row in claims(import_engine)}
    matches = Journal(instance_profile.data_dir).state().matches.values()
    assert [item.record.key for item in matches if item.decision == "review"] == [
        "manufacturer_part:1"
    ]


def test_owner_data_outside_the_mapping_is_reported(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    site = instance_site
    site.one("supplier_part", 1)["pack_quantity"] = "0.5 m"
    site.one("supplier_part", 2).update(available=40.0, availability_updated="2026-12-16 08:30")
    site.one("supplier_part", 3)["manufacturer_part"] = None
    site.one("manufacturer_part", 1)["link"] = "https://example.com/alpha/10k"
    site.add("manufacturer_part", like=2, part=1, MPN="SMA-R0603-10K-ALT")
    site.add("attachment", like=1, link=None, attachment="/media/report.pdf")
    site.add("attachment", like=1, model_type="purchaseorder", model_id=1)
    site.add("supplier_price_break", like=1, quantity=2.5)
    site.add("manufacturer_part", like=2, MPN=None)
    template = site.add("parameter_template", like=1, name="compliance.rohs_status", units="")
    site.add(
        "parameter",
        like=1,
        template=template["pk"],
        model_type="company.manufacturerpart",
        model_id=2,
        data="compliant",
    )
    result = imported()
    assert result["status"] == "partial"
    skipped = result["exchange"]["skipped"]
    # Part 1 now has two manufacturer parts, so its parameters describe neither of them.
    assert skipped["several_manufacturer_parts"] == 1
    assert skipped["uploaded_file"] == 1
    assert skipped["mpn_missing"] == 1
    assert skipped["value_invalid"] == 1
    assert skipped["subject_not_exchanged"] == 4
    report = instance_profile.report(result["run_id"])
    assert report["unread_values"] == [
        {
            "field": "pack_quantity",
            "key": "1",
            "reason": "value_invalid",
            "resource": "supplier_part",
        },
        {
            "field": "quantity",
            "key": "11",
            "reason": "value_invalid",
            "resource": "supplier_price_break",
        },
    ]
    found = claims(import_engine)
    assert {row["value_text"] for row in found if row["field_id"] == "compliance.rohs_status"} == {
        "compliant"
    }
    assert [
        str(row["value_number"].normalize()) for row in found if row["field_id"] == "stock.quantity"
    ] == ["4E+1"]
    assert {"product_page"} == {
        row["value_text"] for row in found if row["field_id"] == "document.kind"
    }
    offers = {
        row.counterpart_key: row.kn_id
        for row in current_ledger(instance_profile).bindings
        if row.resource == "supplier_part"
    }
    assert not [
        row for row in found if (row["kn_id"], row["field_id"]) == (offers["3"], "offer.variant")
    ]
