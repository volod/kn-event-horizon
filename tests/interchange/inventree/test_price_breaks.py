"""An InvenTree plan creates a price break only with its price, quantity and currency."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from kn.evidence.ranking import Audience
from kn.interchange.export.model import Reading
from kn.interchange.inventree.export.bodies import REQUIRED
from kn.interchange.inventree.export.build import Remote
from kn.interchange.inventree.export.model import MISSING, ExportPlan
from kn.interchange.inventree.export.profile import ExportProfile
from kn.interchange.inventree.export.store import load_plan, save_plan
from kn.interchange.ledger.model import Binding
from kn.interchange.ledger.series import observation_series
from tests.interchange.inventree.test_write_export import (
    ROOT,
    _adapter,
    _binding,
    _listed,
    _offer_snapshot,
    _plan,
)
from tests.interchange.ledger_fixture import kn

BREAK = "supplier_price_break"
QUANTITY, PRICE, CURRENCY = "price.quantity", "price.unit_price", "price.currency"
SHARED = Audience(name="shared", rights=frozenset({"permitted"}))
SECRET = "4.2137"
OFFER = kn("b3")

type Readings = tuple[Reading, ...]


def _break(quantity: str = "1", /, **changes: Reading | None) -> Readings:
    """The readings of one price break. A change replaces or removes the reading of a field."""
    conditions = {"break_qty": quantity}
    values = {QUANTITY: quantity, PRICE: SECRET, CURRENCY: "EUR"}
    stated = {
        field_id: Reading(field_id, "added", value, True, conditions=conditions, rights="permitted")
        for field_id, value in values.items()
    }
    for name, change in changes.items():
        field_id = f"price.{name}"
        if change is None:
            del stated[field_id]
        else:
            stated[field_id] = replace(change, field_id=field_id, conditions=conditions)
    return tuple(stated.values())


def _series(quantity: str = "1") -> str:
    return observation_series({"break_qty": quantity})


RESTRICTED = Reading("", "added", SECRET, True, rights="restricted")
EMPTIED = Reading("", "emptied", missing_reason="source_empty", rights="permitted")
QUOTE = Reading("", "added", missing_reason="requires_vendor_quote", rights="permitted")


def _planned(*breaks: Readings, **extra: object) -> ExportPlan:
    profile = ExportProfile(profile_id="supply", create_parts=True)
    return _plan(_offer_snapshot(*breaks), profile, audience=SHARED, **extra)


def _created(plan: ExportPlan) -> list[tuple[str, str]]:
    return [
        (item.resource, item.series)
        for item in plan.objects
        if item.resource in {BREAK, "supplier_part"} and item.action == "create"
    ]


def _blocked(plan: ExportPlan) -> list[tuple[str, str, str, str]]:
    return [(item.resource, item.kn_id, item.series, item.reason) for item in plan.blocked]


def _reason(*fields: str) -> str:
    return MISSING + ", ".join(fields)


@pytest.mark.parametrize(
    ("changes", "missing", "excluded"),
    [
        ({"unit_price": RESTRICTED}, (PRICE,), 1),
        ({"unit_price": EMPTIED}, (PRICE,), 0),
        ({"unit_price": QUOTE}, (PRICE,), 0),
        ({"unit_price": None}, (PRICE,), 0),
        ({"quantity": None}, (QUANTITY,), 0),
        ({"currency": None}, (CURRENCY,), 0),
        ({"currency": None, "unit_price": RESTRICTED}, (CURRENCY, PRICE), 1),
    ],
    ids=["restricted", "emptied", "quote", "unstated", "quantity", "currency", "two"],
)
def test_an_incomplete_price_break_is_blocked_and_names_the_missing_fields(
    tmp_path: Path, changes: dict[str, Reading | None], missing: tuple[str, ...], excluded: int
) -> None:
    plan = _planned(_break(**changes))
    assert _blocked(plan) == [(BREAK, OFFER, _series(), _reason(*missing))]
    # The offer has no other field, so nothing else needs its supplier part.
    assert _created(plan) == []
    assert plan.excluded_rights == excluded
    assert (SECRET in json.dumps(plan.document())) is False
    save_plan(tmp_path, plan)
    assert load_plan(tmp_path, plan.plan_id) == plan


@pytest.mark.parametrize("price", [SECRET, "0"])
def test_a_complete_price_break_is_created_with_its_supplier_part(price: str) -> None:
    stated = Reading("", "added", price, True, rights="permitted")
    plan = _planned(_break(unit_price=stated))
    assert plan.blocked == ()
    assert _created(plan) == [("supplier_part", ""), (BREAK, _series())]
    (created,) = (item for item in plan.objects if item.resource == BREAK)
    assert {field.field_id: field.after for field in created.fields} == {
        QUANTITY: "1",
        PRICE: price,
        CURRENCY: "EUR",
    }


@pytest.mark.parametrize("complete", ["1", "100"])
def test_a_complete_price_break_does_not_wait_for_an_incomplete_one(complete: str) -> None:
    breaks = [
        _break(quantity, **({} if quantity == complete else {"unit_price": EMPTIED}))
        for quantity in ("1", "100")
    ]
    plan = _planned(*breaks)
    (other,) = {"1", "100"} - {complete}
    assert _created(plan) == [("supplier_part", ""), (BREAK, _series(complete))]
    assert _blocked(plan) == [(BREAK, OFFER, _series(other), _reason(PRICE))]


def _bound() -> tuple[Binding, ...]:
    offer = _binding("supplier_part", "core.supplier_offer", OFFER, "7")
    price = _binding(BREAK, "core.price_observation", OFFER, "9")
    return offer, replace(price, series=_series())


@pytest.mark.parametrize("price", [RESTRICTED, EMPTIED])
def test_a_bound_price_break_still_updates_its_changed_fields(price: Reading) -> None:
    remote = Remote(BREAK, "9", {QUANTITY: "1", PRICE: "4", CURRENCY: "USD"})
    plan = _planned(
        _break(unit_price=price),
        bindings=_bound(),
        remotes=(remote, *_listed(_bound()[0])),
        last_writes={(BREAK, "9", CURRENCY): "USD"},
    )
    assert plan.blocked == ()
    (update,) = (item for item in plan.objects if item.resource == BREAK)
    assert (update.action, update.counterpart_key) == ("update", "9")
    assert [(field.field_id, field.after) for field in update.fields] == [(CURRENCY, "EUR")]


def test_a_bound_price_break_that_is_gone_is_not_created_without_its_price() -> None:
    offer, _ = _bound()
    plan = _planned(_break(unit_price=RESTRICTED), bindings=_bound(), remotes=_listed(offer))
    assert _created(plan) == []
    assert _blocked(plan) == [(BREAK, OFFER, _series(), _reason(PRICE))]


def test_the_required_fields_cover_those_of_the_reviewed_schema() -> None:
    path = ROOT / "interchange/inventree/schemas/570/snapshot.json"
    resources = json.loads(path.read_text(encoding="ascii"))["resources"]
    (operations,) = (item["operations"] for item in resources if item["resource"] == BREAK)
    (create,) = (item for item in operations if item["operation"] == "create")
    required = {field["name"] for field in create["fields"] if field.get("required_on_create")}
    mapping = _adapter().resource(BREAK)
    assert mapping is not None and mapping.subject is not None
    natives = {field.native for field in mapping.fields if field.field_id in REQUIRED[BREAK]}
    assert required - {mapping.subject.native} <= natives
