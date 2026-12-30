"""An import sees every owner edit, stores right times, and a repeated run adds nothing."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
import sqlalchemy as sa

from kn.contracts.sqlalchemy import metadata
from kn.engine.profile import deployed_contracts
from kn.identity.journal import Journal
from kn.identity.store import contract
from kn.review.queue import items
from kn.review.queue_store import submit
from kn.review.targets import ContractResolver
from tests.integration.test_review_queue import ACTOR, request
from tests.interchange.inventree.import_support import (
    INSTANCE,
    SOURCE,
    ProfileFile,
    claims,
    current_ledger,
    rebuild_all,
    rows,
    run,
    signature,
)
from tests.interchange.inventree.instance_site import InstanceSite
from tests.interchange.inventree.planted import text, vendor, write

ORGANIZATION = "core.organization"
LONG = "part.description_long"
# A tenth of it is the share of the metadata: four of the seven bound objects that can hold fields.
BUDGET, RUNS = 40, 2

type Runner = Callable[..., dict[str, Any]]


@pytest.fixture
def imported(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    caplog: pytest.LogCaptureFixture,
) -> Runner:
    return lambda *arguments, **options: run(instance_profile, caplog, *arguments, **options)


def _journals(profile: ProfileFile) -> tuple[bytes, bytes]:
    """Every event of the identity journal and of the exchange ledger."""
    ledger = profile.data_dir / "exchange" / INSTANCE / "ledger-v1.jsonl"
    return Journal(profile.data_dir).path.read_bytes(), ledger.read_bytes()


def _values(engine: sa.Engine, field_id: str) -> list[Any]:
    """What the instance stated for a field, oldest first. None is an emptied field."""
    found = [
        row for row in claims(engine) if (row["source_id"], row["field_id"]) == (SOURCE, field_id)
    ]
    return [row["value_text"] for row in sorted(found, key=lambda row: row["recorded_at"])]


def _incremental(profile: ProfileFile, size: int, overlap: int = 0) -> None:
    profile.config["access"]["pagination"]["page_size"] = size
    profile.config["cursor"] = {
        "strategy": "updated_since",
        "field": "updated",
        "overlap_seconds": overlap,
        "backfill_namespace": "history",
    }
    profile.save()


def _accept(engine: sa.Engine, profile: ProfileFile, kn_id: str) -> None:
    """A person links the one waiting record to a known object."""
    resolver = ContractResolver.registered(deployed_contracts())
    with engine.begin() as connection:
        (item,) = [
            found
            for found in items(connection, resolver, Journal(profile.data_dir)).values()
            if found.kind in {"identity_match", "identity_drift"}
        ]
        submit(
            connection,
            profile.data_dir,
            "microelectronics",
            resolver,
            request(item, kn_id, at=datetime.now(UTC)),
            lambda: ACTOR,
            lambda: datetime.now(UTC),
        )


def test_an_edit_in_the_metadata_is_imported_within_the_stated_runs(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    instance_profile.config["access"]["request_budget"]["max_requests"] = BUDGET
    instance_profile.save()
    stated = {"fields": {LONG: "Entered before the first import"}}
    instance_site.metadata["manufacturer_part", 1] = stated
    imported()
    assert _values(import_engine, LONG) == ["Entered before the first import"]

    def within(expected: list[Any]) -> None:
        for _ in range(RUNS):
            result = imported()
            reads = result["metadata_reads"]
            assert (reads["objects"], reads["read"], reads["runs"]) == (7, 4, RUNS)
            assert result["requests_used"] == 12 + 4
        assert _values(import_engine, LONG) == expected
        before = _journals(instance_profile)
        for _ in range(RUNS):
            assert imported()["status"] == "not_modified"
        assert _journals(instance_profile) == before, "an unchanged reading adds nothing"

    known = ["Entered before the first import"]
    instance_site.metadata["manufacturer_part", 4] = {"fields": {LONG: "Edited by the owner"}}
    # A run that fails after its first turn reads no object for good, so it moves no position.
    position = instance_profile.data_dir / "exchange" / INSTANCE / "metadata-position.json"
    assert not position.exists(), "the first run had no bound object to read"
    turns = iter((False, True))
    instance_site.before = lambda request: (
        httpx.Response(403)
        if "/api/metadata/manufacturerpart/" in request.url.path and next(turns, False)
        else None
    )
    imported(exit_code=1)
    assert not position.exists()
    instance_site.before = lambda _request: None
    within([*known, "Edited by the owner"])
    # The owner removes the key. The field is empty then, as an emptied native field is.
    instance_site.metadata["manufacturer_part", 4] = {"fields": {}}
    within([*known, "Edited by the owner", None])

    expected, journals = signature(import_engine), _journals(instance_profile)
    rebuild_all(import_engine, instance_profile.data_dir)
    assert signature(import_engine) == expected
    assert _journals(instance_profile) == journals


def test_a_metadata_value_that_kn_wrote_is_an_echo_and_a_wrong_one_is_reported(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    imported()
    binding = next(
        row
        for row in current_ledger(instance_profile).bindings
        if (row.resource, row.counterpart_key) == ("manufacturer_part", "2")
    )
    write(instance_profile, binding, LONG, "Written by KN", datetime.now(UTC))
    instance_site.metadata["manufacturer_part", 2] = {"fields": {LONG: "Written by KN"}}
    instance_site.metadata["manufacturer_part", 3] = {"fields": {LONG: {"not": "text"}}}
    result = imported()
    assert _values(import_engine, LONG) == []
    assert (result["status"], result["exchange"]["unread_fields"]) == (
        "partial",
        {"value_invalid": 1},
    )
    before = _journals(instance_profile)
    again = imported()
    assert (again["status"], again["claim_count"]) == ("partial", 0)
    for shown in (result, again):
        assert shown["exchange"]["unread_metadata"] == [f"manufacturer_part:3 {LONG}"]
    assert _journals(instance_profile) == before
    instance_site.metadata["manufacturer_part", 2] = {"fields": {LONG: "Changed by the owner"}}
    imported()
    assert _values(import_engine, LONG) == ["Changed by the owner"]


def test_an_instance_in_another_zone_gives_utc_times(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    instance_profile.config["access"]["adapter"]["timezone"] = "Europe/Kyiv"
    instance_profile.save()
    prices = instance_site.objects["supplier_price_break"]
    for item, stated in zip(
        prices, ("2026-01-15 12:00", "2026-07-15 12:00", "2026-10-25 03:30"), strict=False
    ):
        item["updated"] = stated
    result = imported()
    known = {row["record_key"]: row["event_at"] for row in _price_times(import_engine)}
    assert known["supplier_price_break:1"] == datetime(2026, 1, 15, 10, tzinfo=UTC)
    assert known["supplier_price_break:2"] == datetime(2026, 7, 15, 9, tzinfo=UTC)
    # The clock showed this time twice, so the price has no time, and the report says so.
    assert known["supplier_price_break:3"] is None
    assert result["status"] == "partial"
    report = instance_profile.report(result["run_id"])
    assert report["unread_values"] == [
        {
            "field": "updated",
            "key": "3",
            "reason": "time_unclear",
            "resource": "supplier_price_break",
        }
    ]


def _price_times(engine: sa.Engine) -> list[dict[str, Any]]:
    records = metadata(contract()).tables["identity.source_records"]
    keys = {row["record_id"]: row["native_key"] for row in rows(engine, sa.select(records))}
    return [
        {"record_key": keys[row["record_id"]], "event_at": row["event_at"]}
        for row in claims(engine)
        if row["field_id"] == "price.unit_price"
    ]


def test_a_change_in_the_repeated_hour_is_read(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    instance_profile.config["access"]["adapter"]["timezone"] = "Europe/Kyiv"
    _incremental(instance_profile, 1)
    parts = instance_site.objects["supplier_part"]
    # The order of the server follows the real times, which the text of the hour does not show.
    real = {item["pk"]: datetime(2026, 10, item["pk"], tzinfo=UTC) for item in parts}
    for item in parts:
        item["updated"] = f"2026-10-{item['pk']:02d} 03:00"
    instance_site.order = lambda resource, item: (
        real[item["pk"]] if resource == "supplier_part" else None
    )
    instance_site.one("supplier_part", 6)["updated"] = "2026-10-25 02:50"
    real[6] = datetime(2026, 10, 24, 23, 50, tzinfo=UTC)
    imported()
    # 03:10 and 03:05 after the change, then 03:50 before it.
    for pk, stated, at in (
        (1, "2026-10-25 03:50", datetime(2026, 10, 25, 0, 50, tzinfo=UTC)),
        (2, "2026-10-25 03:05", datetime(2026, 10, 25, 1, 5, tzinfo=UTC)),
        (3, "2026-10-25 03:10", datetime(2026, 10, 25, 1, 10, tzinfo=UTC)),
    ):
        instance_site.one("supplier_part", pk).update(packaging=f"Edited {pk}", updated=stated)
        real[pk] = at
    imported()
    assert {"Edited 1", "Edited 2", "Edited 3"} <= set(_values(import_engine, "offer.packaging"))


def test_a_partial_run_that_repeats_adds_nothing_and_a_decided_review_loads(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    fields = {"organization.name": text("Seed Maker Alpha Inc")}
    known = vendor(import_engine, instance_profile, ORGANIZATION, "org", fields)
    first = imported()
    before, expected = _journals(instance_profile), signature(import_engine)
    for _ in range(2):
        again = imported()
        # The company still waits, so the run still asks for attention.
        assert (again["status"], again["claim_count"]) == ("partial", 0)
        assert again["exchange"]["skipped"] == first["exchange"]["skipped"]
        assert again["report"] == first["report"]
    assert _journals(instance_profile) == before
    assert signature(import_engine) == expected

    # A change of another object loads, and the company is not asked about again.
    instance_site.one("company", 2)["website"] = "https://beta.example.com"
    assert imported()["status"] == "partial"
    before = _journals(instance_profile)
    assert imported()["claim_count"] == 0
    assert _journals(instance_profile) == before

    _accept(import_engine, instance_profile, known)
    settled = imported()
    assert settled["status"] == "success"
    assert settled["exchange"]["loaded"]["manufacturer_part"] == 4
    assert imported()["status"] == "not_modified"
    journals = _journals(instance_profile)
    own = [row for row in claims(import_engine) if row["source_id"] == SOURCE]
    rebuild_all(import_engine, instance_profile.data_dir)
    assert [row for row in claims(import_engine) if row["source_id"] == SOURCE] == own
    assert _journals(instance_profile) == journals


def test_an_update_cursor_does_not_pass_an_object_that_waits(
    import_engine: sa.Engine,
    instance_profile: ProfileFile,
    instance_site: InstanceSite,
    imported: Runner,
) -> None:
    for item in instance_site.objects["supplier_part"]:
        item["updated"] = f"2026-12-{item['pk']:02d} 09:00"
    _incremental(instance_profile, 1)
    imported()
    first = _journals(instance_profile)
    assert imported()["status"] == "not_modified", "a shorter listing is no change"
    assert _journals(instance_profile) == first

    offer = instance_site.one("supplier_part", 1)
    offer.update(SKU="SSX-0001-NEW", updated="2026-12-10 09:00")
    # Two newer changes: the listing ends with the page that reaches the cursor.
    for key in (2, 3):
        newer = {"packaging": "Bag", "updated": f"2026-12-1{key} 09:00"}
        instance_site.one("supplier_part", key).update(newer)
    waiting = {"identity_review": 1, "subject_unresolved": 2}
    assert imported()["exchange"]["skipped"] == waiting, "its two prices wait with it"
    before = _journals(instance_profile)
    assert imported()["status"] == "partial"
    assert _journals(instance_profile) == before
    bound = next(
        row.kn_id
        for row in current_ledger(instance_profile).bindings
        if (row.resource, row.counterpart_key) == ("supplier_part", "1")
    )
    _accept(import_engine, instance_profile, bound)
    assert imported()["status"] == "success"
    assert "SSX-0001-NEW" in _values(import_engine, "offer.sku")
