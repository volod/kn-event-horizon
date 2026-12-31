"""A price break, a parameter or a template that the owner deleted returns with one plan and apply."""

from collections import Counter
from collections.abc import Callable
from dataclasses import replace

import pytest

from kn.i18n import Translator
from kn.i18n.inventree_output import inventree_result
from kn.interchange.export.model import Snapshot
from kn.interchange.inventree.export.apply import ApplyResult
from kn.interchange.inventree.export.creates import CreateLog
from kn.interchange.inventree.export.errors import ExportError
from kn.interchange.inventree.export.model import (
    GONE,
    KNOWN_HERE,
    NO_OWNER,
    PROBE_REQUESTS,
    ExportPlan,
)
from kn.interchange.ledger.model import Binding
from kn.interchange.ledger.validate import problems
from kn.interchange.load import load
from kn.interchange.sync.session import Session
from tests.interchange.inventree.test_parameter_details import LIMIT, _known, _observed
from tests.interchange.inventree.test_stale_edits import (
    BREAKS,
    COMPANIES,
    PRICE,
    Owner,
    _company,
    _conflicts,
    _fields,
    _prices,
    owner,
)
from tests.interchange.inventree.test_write_export import ROOT, SOURCE, _session
from tests.interchange.ledger_fixture import kn

__all__ = ["owner"]
PARAMETERS, TEMPLATES = "/api/parameter/", "/api/parameter/template/"
OFFERS, PARTS = "/api/company/part/", "/api/part/"
MAKER_PARTS = "/api/company/part/manufacturer/"
BREAK, PARAMETER, TEMPLATE = "supplier_price_break", "parameter", "parameter_template"
ENDPOINTS = {BREAK: BREAKS, PARAMETER: PARAMETERS, TEMPLATE: TEMPLATES}
# InvenTree deletes the parameters of a template together with it.
LOST = {BREAK: {BREAK}, PARAMETER: {PARAMETER}, TEMPLATE: {PARAMETER, TEMPLATE}}
RESOURCES = pytest.mark.parametrize("resource", sorted(ENDPOINTS))


def _known_here(price: str = "0.42", raw: str = "5", **changes: object) -> Snapshot:
    """A company with a parameter, and its offer with a price break."""
    observed = _observed(LIMIT, raw, **changes)  # type: ignore[arg-type]
    base = _prices(price)
    return replace(base, observations=(*base.observations, observed))


def _delete(owner: Owner, resource: str) -> str:
    (key,) = owner.site.objects[ENDPOINTS[resource]]
    owner.site.delete(ENDPOINTS[resource], key)
    return str(key)


def _bindings(owner: Owner, resource: str) -> list[Binding]:
    rows = _session(owner.data).rows()
    # A second write of one field is refused with its receipts: task `exchange-ledger-history`.
    assert problems(replace(rows, receipts=()), load(ROOT)) == []
    return [row for row in rows.bindings if row.resource == resource]


def _creates(plan: ExportPlan) -> dict[str, str | None]:
    return {item.resource: item.counterpart_key for item in plan.objects if item.action == "create"}


def _gone(result: ApplyResult) -> list[str]:
    return [item.resource for item in result.gone]


def _blocked(plan: ExportPlan) -> dict[str, str]:
    return {item.resource: item.reason for item in plan.blocked}


def _there_once(owner: Owner, snapshot: Snapshot) -> None:
    """Each object is there with one active binding, and nothing is left to send."""
    for resource, endpoint in ENDPOINTS.items():
        (row,) = owner.site.created(endpoint)
        active = [item for item in _bindings(owner, resource) if item.ended_at is None]
        assert [item.counterpart_key for item in active] == [str(row["pk"])]
    plan = owner.plan(snapshot)
    assert (plan.objects, plan.conflicts, plan.blocked) == ((), (), ())


@RESOURCES
@pytest.mark.parametrize("changed", [False, True], ids=["same", "changed"])
def test_a_deleted_object_is_created_again(owner: Owner, resource: str, changed: bool) -> None:
    owner.apply(owner.plan(_known_here()))
    old = _delete(owner, resource)
    snapshot = _known_here("0.55", "6") if changed else _known_here()
    plan = owner.plan(snapshot)
    creates = _creates(plan)
    assert creates.keys() == LOST[resource] and creates[resource] == old
    assert plan.blocked == () and plan.conflicts == ()
    result = owner.apply(plan)
    assert (result.changed, result.left, result.gone, result.skipped) == ((), (), (), 0)
    assert {item.outcome for item in result.receipts} == {"read_back_equal"}
    assert len(result.receipts) == sum(len(item.fields) for item in plan.objects)
    assert owner.row(BREAKS)["price"] == ("0.55" if changed else "0.42")
    assert owner.row(PARAMETERS)["data"] == ("6" if changed else "5")
    if not changed:
        assert problems(_session(owner.data).rows(), load(ROOT)) == []
    ended, active = _bindings(owner, resource)
    assert (ended.counterpart_key, ended.status) == (old, "counterpart_missing")
    assert active.counterpart_key != old and active.ended_at is None
    owner.site.requests.clear()
    again = owner.apply(plan)
    assert (again.receipts, owner.site.requests) == ((), [])
    _there_once(owner, snapshot)


def _stop_before_the_end(_: Owner, patch: pytest.MonkeyPatch, __: str) -> None:
    patch.setattr(Session, "end", _stopped)


def _stop_at_the_create(owner: Owner, _: pytest.MonkeyPatch, resource: str) -> None:
    owner.site.fail("POST", ENDPOINTS[resource], 503)


def _stop_after_the_create(owner: Owner, _: pytest.MonkeyPatch, resource: str) -> None:
    owner.site.fail("POST", ENDPOINTS[resource], 502, after=True)


def _stop_before_the_binding(_: Owner, patch: pytest.MonkeyPatch, __: str) -> None:
    patch.setattr(Session, "bind", _stopped)


def _stopped(*_: object, **__: object) -> None:
    raise ConnectionError("stopped")


@RESOURCES
@pytest.mark.parametrize("replanned", [False, True], ids=["resumed", "replanned"])
@pytest.mark.parametrize(
    "stop",
    [_stop_before_the_end, _stop_at_the_create, _stop_after_the_create, _stop_before_the_binding],
)
def test_a_stopped_apply_leaves_one_object(
    owner: Owner,
    monkeypatch: pytest.MonkeyPatch,
    resource: str,
    stop: Callable[[Owner, pytest.MonkeyPatch, str], None],
    replanned: bool,
) -> None:
    snapshot = _known_here()
    owner.apply(owner.plan(snapshot))
    _delete(owner, resource)
    plan = owner.plan(snapshot)
    with monkeypatch.context() as patch:
        stop(owner, patch, resource)
        with pytest.raises((ExportError, ConnectionError)):
            owner.apply(plan)
    result = owner.apply(owner.plan(snapshot) if replanned else plan)
    assert (result.changed, result.left, result.gone) == ((), (), ())
    _there_once(owner, snapshot)


@pytest.mark.parametrize(
    ("resource", "changes"),
    [
        (BREAK, {"price": "0.55"}),
        (PARAMETER, {"raw": "6"}),
        (PARAMETER, {"details": {**LIMIT, "parameter.max": "7"}}),
    ],
    ids=["price", "value", "detail"],
)
def test_an_object_deleted_after_the_plan_stops_no_other_write(
    owner: Owner, resource: str, changes: dict[str, object]
) -> None:
    owner.apply(owner.plan(_known_here()))
    base = _prices(str(changes.get("price", "0.42")))
    details = changes.get("details", LIMIT)
    assert isinstance(details, dict)
    observed = _observed(details, str(changes.get("raw", "5")))
    new = _company("e1", name="Other", website="https://other.example")
    snapshot = replace(
        base, objects=(*base.objects, new), observations=(*base.observations, observed)
    )
    plan = owner.plan(snapshot)
    _delete(owner, resource)
    result = owner.apply(plan)
    assert _gone(result) == [resource]
    assert {row["name"] for row in owner.site.created(COMPANIES)} == {"Seller", "Other"}
    owner.apply(owner.plan(snapshot))
    _there_once(owner, snapshot)


def test_a_new_parameter_waits_when_its_template_was_deleted_after_the_plan(owner: Owner) -> None:
    owner.apply(owner.plan(_known_here()))
    base = _known_here()
    part = base.objects[1]
    second = replace(base.observations[-1], subject_kn_id=part.kn_id, subject_class=part.class_id)
    snapshot = replace(base, observations=(*base.observations, second))
    plan = owner.plan(snapshot)
    assert _creates(plan) == {PARAMETER: None}
    _delete(owner, TEMPLATE)
    result = owner.apply(plan)
    assert [(item.resource, item.kn_id) for item in result.gone] == [(PARAMETER, part.kn_id)]
    assert (result.receipts, owner.site.created(PARAMETERS)) == ((), [])
    owner.apply(owner.plan(snapshot))
    assert len(owner.site.created(TEMPLATES)) == 1
    assert {row["model_type"] for row in owner.site.created(PARAMETERS)} == {
        "company.company",
        "company.manufacturerpart",
    }
    after = owner.plan(snapshot)
    assert (after.objects, after.blocked, after.conflicts) == ((), (), ())


@pytest.mark.parametrize("before", [True, False], ids=["before-plan", "after-plan"])
@pytest.mark.parametrize("logged", [True, False], ids=["logged", "other-kn-id"])
def test_a_price_break_that_the_owner_entered_again_keeps_its_price(
    owner: Owner, before: bool, logged: bool
) -> None:
    snapshot = _known_here()
    owner.apply(owner.plan(snapshot))
    row = dict(owner.row(BREAKS))
    old = _delete(owner, BREAK)
    if not logged:
        # A merge gives the binding to an object whose create this log does not name.
        CreateLog(_session(owner.data).journal.path.parent).path.unlink()

    def enter() -> None:
        owner.site.objects[BREAKS][90] = {**row, "pk": 90, "price": "9"}

    if before:
        enter()
    plan = owner.plan(snapshot)
    assert _creates(plan) == {BREAK: old}
    if not before:
        enter()
    result = owner.apply(plan)
    assert _fields(result) == [("90", PRICE)]
    assert [item["price"] for item in owner.site.created(BREAKS)] == ["9"]
    assert [item.counterpart_key for item in _bindings(owner, BREAK)] == [old, "90"]
    assert _conflicts(owner.plan(snapshot)) == [(PRICE, "0.42", "9")]


@pytest.mark.parametrize("resource", [PARAMETER, TEMPLATE])
def test_the_same_object_that_the_owner_entered_again_is_bound(owner: Owner, resource: str) -> None:
    owner.apply(owner.plan(_known_here()))
    row = dict(owner.row(ENDPOINTS[resource]))
    _delete(owner, resource)
    owner.site.objects[ENDPOINTS[resource]][90] = {**row, "pk": 90}
    result = owner.apply(owner.plan(_known_here()))
    assert (result.changed, result.gone, result.left) == ((), (), ())
    assert _bindings(owner, resource)[-1].counterpart_key == "90"
    _there_once(owner, _known_here())


def test_an_object_that_a_listing_missed_keeps_its_binding(owner: Owner) -> None:
    owner.apply(owner.plan(_known_here()))
    key, row = next(iter(owner.site.objects[BREAKS].items()))
    del owner.site.objects[BREAKS][key]
    plan = owner.plan(_known_here("0.55"))
    owner.site.objects[BREAKS][key] = row
    result = owner.apply(plan)
    assert _fields(result) == [(str(key), PRICE)]
    (binding,) = _bindings(owner, BREAK)
    assert binding.ended_at is None and owner.row(BREAKS)["price"] == "0.42"
    owner.apply(owner.plan(_known_here("0.55")))
    assert owner.row(BREAKS)["price"] == "0.55"


def test_what_only_this_instance_stated_is_blocked_when_it_is_gone(owner: Owner) -> None:
    owner.apply(owner.plan(_known_here()))
    _delete(owner, BREAK)
    snapshot = _known_here()
    price = snapshot.observations[0]
    stated = tuple(replace(item, source_id=SOURCE) for item in price.readings)
    plan = owner.plan(
        replace(snapshot, observations=(replace(price, readings=stated), snapshot.observations[1]))
    )
    assert plan.objects == () and _blocked(plan) == {BREAK: KNOWN_HERE}


def test_a_price_break_waits_for_its_supplier_part_and_returns_with_it(owner: Owner) -> None:
    owner.apply(owner.plan(_known_here()))
    (key,) = owner.site.objects[OFFERS]
    owner.site.delete(OFFERS, key)
    plan = owner.plan(_known_here())
    assert plan.objects == () and _blocked(plan) == {BREAK: NO_OWNER}
    # The next import ends the binding of the supplier part.
    session = _session(owner.data)
    (offer,) = _bindings(owner, "supplier_part")
    session.end(offer, owner.at)
    plan = owner.plan(_known_here())
    assert _creates(plan).keys() == {"supplier_part", BREAK}
    assert owner.apply(plan).gone == ()
    _there_once(owner, _known_here())


def test_a_price_break_is_left_out_with_its_new_supplier_part(owner: Owner) -> None:
    owner.apply(owner.plan(_known_here()))
    (key,) = owner.site.objects[OFFERS]
    owner.site.delete(OFFERS, key)
    (offer,) = _bindings(owner, "supplier_part")
    _session(owner.data).end(offer, owner.at)
    plan = owner.plan(_known_here())
    owner.row()["is_supplier"] = False
    result = owner.apply(plan)
    assert [item.resource for item in result.left] == ["supplier_part", BREAK]
    assert (result.gone, result.receipts, owner.site.created(BREAKS)) == ((), (), [])


def test_a_manufacturer_part_waits_for_a_part_that_is_gone(owner: Owner) -> None:
    snapshot = _prices("0.42")
    owner.site.fail("POST", MAKER_PARTS, 503)
    with pytest.raises(ExportError):
        owner.apply(owner.plan(snapshot))
    owner.site.objects[PARTS].clear()
    plan = owner.plan(snapshot)
    assert plan.objects == ()
    assert _blocked(plan)["manufacturer_part"] == NO_OWNER


@RESOURCES
def test_the_estimate_counts_the_checks(owner: Owner, resource: str) -> None:
    owner.apply(owner.plan(_known_here()))
    _delete(owner, resource)
    plan = owner.plan(_known_here())
    owner.site.requests.clear()
    assert owner.apply(plan).receipts
    assert plan.estimate["total"] == len(owner.site.requests) + PROBE_REQUESTS


def test_a_deleted_company_still_waits_for_an_import(owner: Owner) -> None:
    owner.apply(owner.plan(_known(_observed(LIMIT))))
    owner.site.objects[COMPANIES].clear()
    owner.site.objects[PARAMETERS].clear()
    plan = owner.plan(_known(_observed(LIMIT)))
    assert plan.objects == ()
    assert Counter(item.reason for item in plan.blocked) == {GONE: 1, NO_OWNER: 1}


def test_a_failed_read_ends_no_binding(owner: Owner) -> None:
    owner.apply(owner.plan(_known_here()))
    _delete(owner, BREAK)
    plan = owner.plan(_known_here())
    owner.site.fail("GET", BREAKS, 503)
    with pytest.raises(ExportError):
        owner.apply(plan)
    (binding,) = _bindings(owner, BREAK)
    assert binding.ended_at is None


def test_the_command_names_what_was_deleted_after_the_plan() -> None:
    result: dict[str, object] = {
        "changed": [],
        "claims": 0,
        "gone": [{"kn_id": kn("b3"), "resource": BREAK, "series": "s"}],
        "left": [],
        "plan_id": "p",
        "receipts": 0,
        "skipped": 0,
        "status": "applied",
    }
    assert inventree_result(Translator("en"), result).splitlines()[1:] == [
        "not written, it or its template was deleted since the plan; make a new plan: "
        f"{BREAK} {kn('b3')} s"
    ]
