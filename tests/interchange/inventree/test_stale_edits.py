"""An owner edit made after the plan stays, is reported, and is a conflict in the next plan."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from kn.evidence.ranking import Audience
from kn.evidence.reviews import ReviewItem
from kn.interchange.export.model import ObjectSnapshot, Reading, Snapshot
from kn.interchange.inventree.export.apply import ApplyResult, apply_plan
from kn.interchange.inventree.export.choose import collect
from kn.interchange.inventree.export.creates import CreateLog
from kn.interchange.inventree.export.errors import ExportError
from kn.interchange.inventree.export.http import HttpWriter
from kn.interchange.inventree.export.model import PROBE_REQUESTS, ExportPlan
from kn.interchange.inventree.export.profile import ExportProfile
from kn.interchange.inventree.export.remote import (
    changed_metadata,
    counterpart_objects,
    with_metadata,
)
from kn.interchange.inventree.export.review import FieldHistory, Verdict
from kn.interchange.inventree.session import Connection
from kn.interchange.sync.sent import sent_values
from tests.interchange.inventree.test_write_export import (
    INSTANCE,
    NAME,
    ORIGIN,
    _adapter,
    _offer_snapshot,
    _plan,
    _session,
    company_object,
)
from tests.interchange.inventree.write_site import WriteSite, instance
from tests.interchange.ledger_fixture import kn

COMPANIES = "/api/company/"
BREAKS = "/api/company/price-break/"
WEBSITE, ROLE, TAX = "organization.website", "organization.role", "organization.tax_id"
PRICE = "price.unit_price"
START = datetime(2026, 6, 15, tzinfo=UTC)
PROFILE = ExportProfile(profile_id="supply", create_parts=True)


class Owner:
    """KN and one scripted instance. Each apply takes a later moment."""

    def __init__(self, data: Path, site: WriteSite) -> None:
        self.data, self.site, self.at = data, site, START
        self.opened: list[ReviewItem] = []
        self.verdicts: dict[str, Verdict] = {}
        self.stated: dict[str, frozenset[str]] = {}

    def plan(self, snapshot: Snapshot) -> ExportPlan:
        rows = _session(self.data).rows()
        owners = _adapter().field_owners(INSTANCE, "owner_private")
        chosen, _ = collect(snapshot, _adapter(), owners, Audience(name="internal"))
        wanted = changed_metadata(
            chosen, rows.bindings, sent_values(_session(self.data).journal.read())
        )
        with Connection(instance(self.data)) as connection:
            listed = counterpart_objects(connection, _adapter())
            remotes = with_metadata(connection, _adapter(), listed, wanted)
        return _plan(
            snapshot,
            PROFILE,
            remotes=remotes,
            bindings=rows.bindings,
            last_writes=sent_values(_session(self.data).journal.read()),
            history=replace(FieldHistory.of(rows, ()), verdicts=self.verdicts),
            stated_roles=self.stated,
            started=CreateLog(_session(self.data).journal.path.parent).keys(),
        )

    def apply(self, plan: ExportPlan) -> ApplyResult:
        self.at += timedelta(hours=1)
        self.opened = []
        with Connection(instance(self.data)) as connection:
            return apply_plan(
                plan,
                session=_session(self.data),
                writer=HttpWriter(connection, _adapter()),
                adapter=_adapter(),
                owners=_adapter().field_owners(INSTANCE, "owner_private"),
                at=self.at,
                origin=ORIGIN,
                record_reviews=self.opened.extend,
                require_current=lambda: None,
            )

    def row(self, endpoint: str = COMPANIES) -> dict[str, Any]:
        return self.site.created(endpoint)[0]

    def sent(self) -> int:
        return sum(method == "PATCH" for method, _ in self.site.requests)


@pytest.fixture
def owner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Owner:
    site = WriteSite(_adapter())
    site.install(monkeypatch)
    return Owner(tmp_path, site)


def _company(suffix: str = "b1", **values: str) -> ObjectSnapshot:
    fields = {"name": NAME, "website": WEBSITE, "role": ROLE, "tax": TAX}
    readings = tuple(
        Reading(fields[name], "added", value, True, rights="permitted")
        for name, value in values.items()
    )
    return company_object(kn(suffix), *readings)


def _kn(*companies: ObjectSnapshot) -> Snapshot:
    return Snapshot("2026-06-15T00:00:00Z", companies)


def _fields(result: ApplyResult) -> list[tuple[str, str]]:
    return [(item.counterpart_key, item.field_id) for item in result.changed]


def _conflicts(plan: ExportPlan) -> list[tuple[str, object, object]]:
    return [(item.field_id, item.kn_value, item.counterpart_value) for item in plan.conflicts]


def _written(result: ApplyResult) -> set[str]:
    assert {item.outcome for item in result.receipts} <= {"read_back_equal"}
    return {item.field_id for item in result.receipts}


def test_an_edit_after_the_plan_stays_and_the_rest_is_applied(owner: Owner) -> None:
    owner.apply(owner.plan(_kn(_company(name="A", website="https://a.example"))))
    owner.apply(
        owner.plan(_kn(_company(name="A", website="https://a.example"), _company("b4", name="B")))
    )
    wanted = _kn(_company(name="A2", website="https://a2.example"), _company("b4", name="B2"))
    plan = owner.plan(wanted)
    first, second = owner.site.created(COMPANIES)
    first["name"] = "Owner Edit"
    result = owner.apply(plan)
    assert first["name"] == "Owner Edit"
    assert (first["website"], second["name"]) == ("https://a2.example", "B2")
    assert _fields(result) == [(str(first["pk"]), NAME)]
    assert _written(result) == {WEBSITE, NAME} and len(result.receipts) == 2
    # The same stale plan reports the field again, and sends nothing.
    sent = owner.sent()
    assert _fields(owner.apply(plan)) == [(str(first["pk"]), NAME)]
    assert owner.sent() == sent
    after = owner.plan(wanted)
    assert after.objects == () and _conflicts(after) == [(NAME, "A2", "Owner Edit")]
    assert owner.apply(after).claims == 1
    assert [item.kind for item in owner.opened] == ["owner_override"]


def test_an_edit_after_a_rejected_conflict_stays(owner: Owner) -> None:
    owner.apply(owner.plan(_kn(_company(name="A"))))
    owner.row()["name"] = "First Edit"
    conflict = owner.plan(_kn(_company(name="A")))
    owner.apply(conflict)
    (candidate,) = owner.opened[0].candidates
    owner.verdicts = {candidate: Verdict("decision", accepted=False)}
    plan = owner.plan(_kn(_company(name="A")))
    assert plan.objects[0].fields[0].before == "First Edit"
    owner.row()["name"] = "Second Edit"
    assert [item[1] for item in _fields(owner.apply(plan))] == [NAME]
    assert owner.row()["name"] == "Second Edit"
    assert _conflicts(owner.plan(_kn(_company(name="A")))) == [(NAME, "A", "Second Edit")]


def test_a_field_that_was_empty_in_the_plan_keeps_what_the_owner_enters(owner: Owner) -> None:
    owner.apply(owner.plan(_kn(_company(name="A"))))
    owner.row()["website"] = ""
    wanted = _kn(_company(name="A", website="https://kn.example"))
    plan = owner.plan(wanted)
    owner.row()["website"] = "https://owner.example"
    assert [item[1] for item in _fields(owner.apply(plan))] == [WEBSITE]
    assert owner.row()["website"] == "https://owner.example"
    assert len(owner.plan(wanted).conflicts) == 1


def test_a_field_that_the_owner_empties_stays_empty(owner: Owner) -> None:
    owner.apply(owner.plan(_kn(_company(name="A", website="https://a.example"))))
    wanted = _kn(_company(name="A", website="https://b.example"))
    plan = owner.plan(wanted)
    owner.row()["website"] = ""
    assert [item[1] for item in _fields(owner.apply(plan))] == [WEBSITE]
    assert owner.row()["website"] == ""
    assert _conflicts(owner.plan(wanted)) == [(WEBSITE, "https://b.example", None)]


def test_the_value_that_kn_would_send_needs_no_write_and_no_report(owner: Owner) -> None:
    owner.apply(owner.plan(_kn(_company(name="A"))))
    plan = owner.plan(_kn(_company(name="A2")))
    owner.row()["name"] = "A2"
    sent = owner.sent()
    result = owner.apply(plan)
    assert (result.receipts, result.changed, result.skipped) == ((), (), 1)
    assert owner.sent() == sent
    after = owner.plan(_kn(_company(name="A2")))
    assert (after.objects, after.conflicts) == ((), ())


def test_a_flag_is_compared_as_the_plan_shows_it(owner: Owner) -> None:
    owner.apply(owner.plan(_kn(_company(name="A", role="manufacturer"))))
    wanted = _kn(_company(name="A", role="distributor"))
    plan = owner.plan(wanted)
    assert plan.objects[0].fields[0].before == "manufacturer"
    assert _written(owner.apply(plan)) == {ROLE}
    assert owner.row()["is_supplier"] is True


def test_a_flag_that_the_owner_clears_after_the_plan_stays_clear(owner: Owner) -> None:
    owner.apply(owner.plan(_kn(_company(name="A", role="manufacturer"))))
    wanted = _kn(_company(name="A", role="distributor"))
    plan = owner.plan(wanted)
    owner.row()["is_manufacturer"] = False
    assert [item[1] for item in _fields(owner.apply(plan))] == [ROLE]
    assert owner.row()["is_supplier"] is False
    assert _conflicts(owner.plan(wanted)) == [(ROLE, "distributor", None)]


def _prices(price: str) -> Snapshot:
    conditions = {"price.currency": "USD", "price.customer_class": "account", "price.quantity": "1"}
    values = {"price.quantity": "1", PRICE: price, "price.currency": "USD"}
    return _offer_snapshot(
        tuple(
            Reading(name, "added", value, True, conditions=conditions, rights="permitted")
            for name, value in values.items()
        )
    )


def _round(site: WriteSite) -> None:
    """InvenTree stores six decimal places."""
    for row in site.created(BREAKS):
        row["price"] = round(Decimal(row["price"]), 6)


@pytest.mark.parametrize("kind", ["plain", "flag", "emptied", "rounded"])
@pytest.mark.parametrize("landed", [True, False])
def test_a_stopped_write_resumes_and_is_sent_once(
    owner: Owner, monkeypatch: pytest.MonkeyPatch, kind: str, landed: bool
) -> None:
    before, after, field_id = {
        "plain": (_kn(_company(name="A")), _kn(_company(name="A2")), NAME),
        "flag": (
            _kn(_company(name="A", role="manufacturer")),
            _kn(_company(name="A", role="distributor")),
            ROLE,
        ),
        "emptied": (
            _kn(_company(name="A")),
            _kn(_company(name="A", website="https://a.example")),
            WEBSITE,
        ),
        "rounded": (_prices("0.0012345678"), _prices("0.0098765432"), PRICE),
    }[kind]
    owner.apply(owner.plan(before))
    _round(owner.site)
    if kind == "emptied":
        owner.row()["website"] = ""
    plan = owner.plan(after)
    assert [field.field_id for item in plan.objects for field in item.fields] == [field_id]
    sent = owner.sent()
    send, read = HttpWriter.write, HttpWriter.read

    def stopped(*_: object) -> str:
        _round(owner.site)
        raise ConnectionError("stopped")

    # Either the reply was lost after the write landed, or the process ended before the call.
    monkeypatch.setattr(HttpWriter, "read" if landed else "write", stopped)
    with pytest.raises(ConnectionError):
        owner.apply(plan)
    monkeypatch.setattr(HttpWriter, "write", send)
    monkeypatch.setattr(HttpWriter, "read", read)
    result = owner.apply(plan)
    assert owner.sent() == sent + int(landed)
    assert result.changed == ()
    outcome = "read_back_equal" if landed else "read_back_differs"
    assert [item.outcome for item in result.receipts] == [outcome]
    assert owner.apply(plan).changed == ()
    assert owner.sent() == sent + int(landed)


def test_an_apply_stopped_at_the_check_sends_the_value_on_resume(
    owner: Owner, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner.apply(owner.plan(_kn(_company(name="A"))))
    plan = owner.plan(_kn(_company(name="A2")))
    owner.site.fail("GET", COMPANIES, 503)
    with pytest.raises(ExportError):
        owner.apply(plan)
    assert _written(owner.apply(plan)) == {NAME}


def test_a_write_of_another_session_is_not_an_owner_edit(
    owner: Owner, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner.apply(owner.plan(_kn(_company(name="A"))))
    plan = owner.plan(_kn(_company(name="A2")))
    current = HttpWriter.current

    def overtaken(self: HttpWriter, *args: Any) -> str:
        monkeypatch.setattr(HttpWriter, "current", current)
        assert len(owner.apply(plan).receipts) == 1
        owner.row()["name"] = "Later Edit"
        return current(self, *args)

    monkeypatch.setattr(HttpWriter, "current", overtaken)
    sent = owner.sent()
    result = owner.apply(plan)
    assert result.changed == () and owner.sent() == sent + 1
    assert owner.row()["name"] == "Later Edit"


def test_an_edit_between_a_stopped_create_and_its_resume_stays(owner: Owner) -> None:
    plan = owner.plan(_kn(_company(name="A", website="https://a.example")))
    owner.site.fail("PATCH", COMPANIES, 503)
    with pytest.raises(ExportError):
        owner.apply(plan)
    owner.row()["website"] = "https://owner.example"
    result = owner.apply(plan)
    assert owner.row()["website"] == "https://owner.example"
    assert [item[1] for item in _fields(result)] == [WEBSITE]


@pytest.mark.parametrize("shape", ["create", "update"])
def test_the_estimate_counts_every_request_of_an_apply(owner: Owner, shape: str) -> None:
    snapshot = _described("first")
    if shape == "update":
        owner.apply(owner.plan(snapshot))
        snapshot = _described("second")
    plan = owner.plan(snapshot)
    owner.site.requests.clear()
    assert owner.apply(plan).receipts
    assert plan.estimate["total"] == len(owner.site.requests) + PROBE_REQUESTS


def _described(text: str) -> Snapshot:
    """A part with its manufacturer, a long description and an offer that names both."""
    base = _offer_snapshot()
    company, part, offer = base.objects

    def reading(field_id: str, value: str) -> Reading:
        return Reading(field_id, "added", value, True, rights="permitted")

    part = replace(
        part,
        readings=(
            reading("part.mpn", "MPN-1"),
            reading("part.manufacturer", company.kn_id),
            reading("part.description_long", text),
        ),
    )
    offer = replace(
        offer,
        readings=(
            reading("offer.sku", "SKU-1"),
            reading("offer.supplier", company.kn_id),
            reading("offer.variant", part.kn_id),
        ),
    )
    return replace(base, objects=(company, part, offer))
