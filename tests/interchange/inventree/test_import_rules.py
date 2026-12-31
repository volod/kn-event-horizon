"""The rules of an import that need no archive: admission, values, the ledger and echoes."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from kn.archive.model import BatchKey, Metadata, Retention
from kn.contracts.document import read_document
from kn.identity.model import SourceKey
from kn.interchange.inventree.imports import ledger
from kn.interchange.inventree.imports.binding_key import stated_kn_id
from kn.interchange.inventree.imports.ledger import COPIED_METADATA, Bound, LedgerView
from kn.interchange.inventree.imports.report import _unmapped
from kn.interchange.inventree.imports.scope import in_scope
from kn.interchange.inventree.imports.source import admit, require_owner_rank, reviewed_adapter
from kn.interchange.inventree.imports.times import Clock, UnclearTime
from kn.interchange.inventree.imports.wire import wire_value
from kn.interchange.ledger.errors import LedgerError
from kn.interchange.load import load
from kn.interchange.sync.journal import Journal
from kn.sources.config import load_crawler_config
from kn.sources.config.schema import CrawlerConfigError
from tests.instants import UTC_CLOCK
from tests.interchange.inventree.import_support import INSTANCE, SOURCE, enabled_config
from tests.interchange.inventree.snapshot_edits import ROOT, target_profile

CONTRACT = load(ROOT)
AT = datetime(2026, 12, 17, 20, tzinfo=UTC)
PART = "core.manufacturer_part"

type Edit = Callable[[dict[str, Any]], Any]


def _kn(number: int) -> str:
    return f"kn:01a285c8-48a6-7103-ab52-{number:012d}"


def test_the_enabled_template_is_admitted() -> None:
    source = admit(enabled_config(), target_profile())
    assert (source.instance_id, source.stream.source_id) == (INSTANCE, SOURCE)
    assert (source.page_size, source.request_budget, source.overlap) == (100, 500, None)
    assert {row.rights for row in source.owners} == {"owner_private"}


REFUSALS: dict[str, tuple[Edit, str]] = {
    "no time zone": (
        lambda c: c["access"]["adapter"].pop("timezone"),
        "$/access/adapter/timezone",
    ),
    "an unknown time zone": (
        lambda c: c["access"]["adapter"].update(timezone="Europe/Atlantis"),
        "$/access/adapter/timezone",
    ),
    "a candidate": (lambda c: c["approval"].update(state="candidate"), "$/approval/state"),
    "another parser": (
        lambda c: c["parse"].update(entry_point="kn.domains.microelectronics.other:parse"),
        "$/parse/entry_point",
    ),
    "a mapping of its own": (
        lambda c: c["mapping"]["fields"].append({"native": "name", "field_id": "part.mpn"}),
        "$/mapping",
    ),
    "blob captures": (lambda c: c["raw"].update(format="blob"), "$/raw/format"),
    "a wider licence": (
        lambda c: c["rights"].update(export_policy="restricted"),
        "$/rights/export_policy",
    ),
    "only an export": (
        lambda c: c["exchange"].update(direction="export"),
        "$/exchange/direction",
    ),
    "a conditional request": (
        lambda c: c["access"]["conditional_requests"].update(etag=True),
        "$/access",
    ),
    "a followed link": (
        lambda c: c["access"]["pagination"].update(strategy="next_link"),
        "$/access/pagination/strategy",
    ),
    "another cursor": (
        lambda c: c["cursor"].update(strategy="id_range", field="pk"),
        "$/cursor",
    ),
    "a stop on skipped objects": (
        lambda c: c["quality"]["batch_stop"].append("quarantine_limit"),
        "$/quality/batch_stop",
    ),
    "nothing to read": (
        lambda c: c["access"]["adapter"].update(resources=["stock"]),
        "$/access/adapter/resources",
    ),
    "an owner of an unmapped field": (
        lambda c: c["exchange"].update(
            field_ownership=[{"resource": "part", "field_id": "part.mpn", "owner": "kn"}]
        ),
        "$/exchange/field_ownership/0",
    ),
    "an ID that no ledger can hold": (
        lambda c: c["identity"].update(source_id="microelectronics:9-inventree"),
        "$/identity/source_id",
    ),
}


@pytest.mark.parametrize("name", REFUSALS)
def test_a_profile_that_the_import_cannot_honour_is_refused(name: str) -> None:
    edit, path = REFUSALS[name]
    config = enabled_config()
    edit(config)
    with pytest.raises(CrawlerConfigError) as refused:
        admit(config, target_profile())
    diagnostic = refused.value.diagnostic()
    assert (diagnostic["path"], diagnostic["rule"]) == (path, "instanceProfile")


def test_an_instance_can_give_a_field_to_the_counterpart() -> None:
    config = enabled_config()
    change = {"resource": "company", "field_id": "organization.name", "owner": "counterpart"}
    config["exchange"]["field_ownership"] = [change]
    owners = {
        (row.resource, row.field_id): row.owner for row in admit(config, target_profile()).owners
    }
    assert owners["company", "organization.name"] == "counterpart"
    assert owners["company", "organization.website"] == "kn"


def test_the_tracked_profiles_name_the_reviewed_adapter() -> None:
    template = read_document(ROOT / "docs/guide/templates/inventree-instance.yaml")
    owner = load_crawler_config(ROOT / "interchange/inventree/instances/vl-itree.yaml")
    for config in (template, owner):
        assert reviewed_adapter(ROOT, config, CONTRACT) == target_profile()
    assert owner["approval"]["state"] == "enabled"
    assert owner["approval"]["reference"] == "vl-itree-read-acceptance-0114"
    require_owner_rank("microelectronics:vl-itree")


def test_an_empty_listing_lists_every_profile_unmapped_field() -> None:
    adapter = target_profile()
    found = _unmapped(SimpleNamespace(adapter=adapter, items={}))
    for mapping in adapter.resources:
        expected = {name: entry.reason for entry in mapping.unmapped for name in entry.native}
        assert found[mapping.resource] == expected


@pytest.mark.parametrize(
    ("field_id", "value", "unit", "expected"),
    [
        ("part.mpn", "LM358DR", None, "LM358DR"),
        ("part.mpn", "  ", None, None),
        ("part.mpn", None, None, None),
        ("offer.pack_quantity", "1", None, 1),
        ("offer.pack_quantity", Decimal("25.0"), None, 25),
        ("price.unit_price", Decimal("0.10"), None, "0.1"),
        ("price.unit_price", 0, None, "0"),
        ("price.observed_at", "2026-12-17 18:07", None, "2026-12-17T18:07:00Z"),
        ("offer.authorized", "True", None, True),
        ("compliance.rohs_status", "compliant", None, "compliant"),
        ("lifecycle.last_ship_date", "2027-06", None, "2027-06"),
        ("physical.length", "1.6", "mm", "0.0016"),
        ("parameter.conditions", None, None, None),
        ("parameter.conditions", {}, None, {}),
        (
            "parameter.conditions",
            {"load": [Decimal("2.50"), 1], "gain": Decimal("0.12345678901234567890")},
            None,
            {"load": [2.5, 1], "gain": "0.12345678901234567890"},
        ),
    ],
)
def test_a_native_value_becomes_its_wire_form(
    field_id: str, value: object, unit: str | None, expected: object
) -> None:
    found = wire_value(value, CONTRACT.fields_by_id[field_id], UTC_CLOCK, unit)
    assert (type(found), found) == (type(expected), expected)


@pytest.mark.parametrize(
    ("field_id", "value", "unit"),
    [
        ("offer.pack_quantity", "0.5 m", None),
        ("offer.pack_quantity", Decimal("2.5"), None),
        ("price.unit_price", "about 3", None),
        ("price.observed_at", "yesterday", None),
        ("offer.authorized", "maybe", None),
        ("compliance.rohs_status", "fine", None),
        ("part.mpn", ["LM358"], None),
        ("physical.length", "1.6", None),
        ("physical.length", "1.6", "kg"),
        ("offer.supplier", "kn:x", None),
        ("parameter.conditions", "at 25 C", None),
        ("parameter.conditions", [{"load": 1}], None),
    ],
)
def test_a_value_that_does_not_fit_is_never_guessed(
    field_id: str, value: object, unit: str | None
) -> None:
    with pytest.raises((ValueError, ArithmeticError)):
        wire_value(value, CONTRACT.fields_by_id[field_id], UTC_CLOCK, unit)


def test_a_time_is_read_in_the_zone_of_the_instance() -> None:
    assert UTC_CLOCK.time("2026-12-17 18:07") == datetime(2026, 12, 17, 18, 7, tzinfo=UTC)
    assert UTC_CLOCK.time("2026-12-17T20:07+02:00") == datetime(2026, 12, 17, 18, 7, tzinfo=UTC)
    assert [UTC_CLOCK.time(value) for value in (None, "", "soon", 7)] == [None] * 4
    kyiv = Clock(ZoneInfo("Europe/Kyiv"), AT)
    assert kyiv.time("2026-07-15 12:00") == datetime(2026, 7, 15, 9, tzinfo=UTC)
    assert kyiv.time("2026-01-15 12:00") == datetime(2026, 1, 15, 10, tzinfo=UTC)
    assert kyiv.time("2026-10-25 03:30+02:00") == datetime(2026, 10, 25, 1, 30, tzinfo=UTC)


def test_a_local_time_that_occurs_twice_or_never_is_not_guessed() -> None:
    """Kyiv sets its clock back at 01:00 UTC on 2026-10-25 and forward at 01:00 on 2026-03-29."""
    zone, twice = ZoneInfo("Europe/Kyiv"), "2026-10-25 03:30"
    with pytest.raises(UnclearTime):
        Clock(zone, AT).exact(twice)
    # The second 03:30 is at 01:30 UTC, so an answer from before it can only mean the first one.
    early = datetime(2026, 10, 25, 1, 10, tzinfo=UTC)
    assert Clock(zone, early).time(twice) == datetime(2026, 10, 25, 0, 30, tzinfo=UTC)
    with pytest.raises(UnclearTime):
        Clock(zone, early + timedelta(minutes=16)).exact(twice)
    assert Clock(zone, AT).time("2026-03-29 03:30") is None
    with pytest.raises(ValueError, match="skips"):
        Clock(zone, AT).exact("2026-03-29 03:30")


def test_a_company_counts_when_it_makes_or_sells_a_listed_part() -> None:
    company = {"pk": 5, "is_manufacturer": False, "is_supplier": False, "is_customer": True}
    assert not in_scope("company", company, {})
    assert in_scope("company", {**company, "is_supplier": True}, {})
    assert in_scope("company", company, {"supplier_part": {"1": {"pk": 1, "supplier": 5}}})
    assert in_scope("part", {"pk": 1}, {})


def test_metadata_claims_a_kn_id_also_when_it_is_unreadable() -> None:
    assert stated_kn_id({}) is None
    assert stated_kn_id({"other": {"kn_id": "x"}}) is None
    assert stated_kn_id({"kn": {"kn_id": _kn(1)}}) == _kn(1)
    assert stated_kn_id({"kn": "broken"}) == ""


def _capture() -> Metadata:
    return Metadata(
        key="page.part.0001",
        batch=BatchKey(
            domain="microelectronics", source_id=SOURCE, run_id="r1", batch_id="inventree-part"
        ),
        record_id="urn:uuid:00000000-0000-4000-8000-000000000001",
        fetch_id="urn:uuid:00000000-0000-4000-9000-000000000001",
        origin_uri="https://inventree-test.localhost:28443/api/part/?limit=100&offset=0",
        fetched_at=AT,
        kind="response",
        status=200,
        mime_type="application/json",
        payload_sha256="a" * 64,
        payload_size=1,
        config_sha256="b" * 64,
        code_sha256="c" * 64,
        retention=Retention(access="owner_private", deletion_scope="fixture"),
        http=None,
        request_sha256=None,
        revisit_of=None,
        decoded_size=1,
    )


def _bound(key: str, number: int, resource: str = "part", class_id: str = PART) -> Bound:
    record = SourceKey(source=SOURCE, key=f"{resource}:{key}")
    return Bound(resource, class_id, key, _kn(number), record, _capture())


def _record(
    tmp_path: Path,
    *bound: Bound,
    copies: tuple[Bound, ...] = (),
    missing: tuple[str, ...] = (),
    day: int = 0,
) -> ledger.Changes:
    return ledger.record(
        tmp_path,
        INSTANCE,
        CONTRACT,
        (),
        bound,
        copies,
        {("part", key): _capture() for key in missing},
        (),
        frozenset({"attachment"}),
        AT + timedelta(days=day),
    )


def _states(view: LedgerView) -> dict[tuple[str, str], str]:
    return {(row.counterpart_key, row.binding_version): row.status for row in view.rows.bindings}


def test_a_repeated_import_adds_nothing_to_the_ledger(tmp_path: Path) -> None:
    assert len(_record(tmp_path, _bound("1", 1), _bound("2", 2)).bound) == 2
    path = Journal(tmp_path, INSTANCE).path
    before = path.read_bytes()
    assert _record(tmp_path, _bound("1", 1), _bound("2", 2), day=1) == ledger.Changes()
    assert path.read_bytes() == before


def test_the_first_object_keeps_a_kn_id_and_hands_it_over_when_it_is_gone(tmp_path: Path) -> None:
    first = _record(tmp_path, _bound("1", 1), _bound("2", 1), _bound("3", 1))
    assert first.duplicates == [("part", "2"), ("part", "3")]
    view = ledger.view(tmp_path, INSTANCE)
    assert _states(view) == {("1", "1"): "active", ("2", "1"): "closed", ("3", "1"): "closed"}
    assert [row.other_counterpart_key for row in view.rows.conflicts] == ["1", "1"]
    again = _record(tmp_path, _bound("1", 1), _bound("2", 1), _bound("3", 1), day=1)
    assert again.duplicates == first.duplicates
    assert len(ledger.view(tmp_path, INSTANCE).rows.bindings) == 3

    _record(tmp_path, _bound("2", 1), _bound("3", 1), missing=("1",), day=2)
    view = ledger.view(tmp_path, INSTANCE)
    assert _states(view)["1", "1"] == "counterpart_missing"
    assert _states(view)["2", "2"] == "active"
    open_rows = {
        (row.kind, row.counterpart_key) for row in view.rows.conflicts if row.resolved_at is None
    }
    assert open_rows == {("counterpart_missing", "1"), ("duplicate_binding", "3")}


def test_copied_metadata_is_a_conflict_only_with_a_bound_object(tmp_path: Path) -> None:
    changes = _record(tmp_path, _bound("1", 1), copies=(_bound("5", 1), _bound("6", 9)))
    assert changes.duplicates == [("part", "5")]
    (conflict,) = ledger.view(tmp_path, INSTANCE).rows.conflicts
    assert conflict.detail == f'{{"reason":"{COPIED_METADATA}"}}'


def test_two_links_to_one_document_are_no_conflict(tmp_path: Path) -> None:
    document = "core.document_reference"
    links = [_bound(key, 1, "attachment", document) for key in ("1", "2")]
    assert _record(tmp_path, *links).duplicates == []
    assert _states(ledger.view(tmp_path, INSTANCE)) == {("1", "1"): "active"}


def test_a_row_that_replay_would_refuse_is_never_appended(tmp_path: Path) -> None:
    with pytest.raises(LedgerError):
        _record(tmp_path, _bound("1", 1), _bound("2", 2, class_id="core.unknown"))
    assert ledger.view(tmp_path, INSTANCE).rows.bindings == ()
