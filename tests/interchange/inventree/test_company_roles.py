"""A part that a plan writes gives its company the role flag without which InvenTree refuses it."""

import json
from dataclasses import replace
from typing import Any

import pytest

from kn.interchange.export.model import ObjectSnapshot, ObservationSnapshot, Reading, Snapshot
from kn.interchange.inventree.export.model import GONE, Blocked, ExportPlan
from kn.interchange.inventree.export.review import Verdict
from kn.interchange.inventree.export.shapes import Remote
from tests.interchange.builders import evident
from tests.interchange.inventree.test_plan_reads import _with_other_maker
from tests.interchange.inventree.test_stale_edits import (
    COMPANIES,
    PROFILE,
    ROLE,
    WEBSITE,
    Owner,
    _company,
    _conflicts,
    _described,
    _fields,
    _kn,
    _written,
    owner,
)
from tests.interchange.inventree.test_write_export import (
    INSTANCE,
    SOURCE,
    _adapter,
    _binding,
    _offer_snapshot,
    _plan,
)
from tests.interchange.ledger_fixture import kn

__all__ = ["owner"]
PARTS, OFFERS = "/api/company/part/manufacturer/", "/api/company/part/"
MAKER, SELLER, PART, OFFER = kn("b1"), kn("b4"), kn("b2"), kn("b3")
BOTH = ["manufacturer", "distributor"]
NO_MAKER = "the company has no role flag for part.manufacturer"
NO_SELLER = "the company has no role flag for offer.supplier"


def _catalogue(*companies: ObjectSnapshot, supplier: str = MAKER) -> Snapshot:
    """A part of the first company, and an offer of it by `supplier`."""
    base = _described("text")
    part, offer = base.objects[1:]
    attributes = tuple(
        evident({**item.value, "original": supplier, "normalized": supplier}, "permitted")
        if item.value["field_id"] == "offer.supplier"
        else item
        for item in offer.attributes
    )
    readings = tuple(
        replace(item, value=supplier) if item.field_id == "offer.supplier" else item
        for item in offer.readings
    )
    offer = replace(offer, attributes=attributes, readings=readings)
    return replace(base, objects=(*companies, part, offer))


def _two(maker: dict[str, str] | None = None) -> Snapshot:
    return _catalogue(
        _company(name="Maker", **(maker or {})), _company("b4", name="Seller"), supplier=SELLER
    )


def _role(company: ObjectSnapshot, value: object, source: str | None = None) -> ObjectSnapshot:
    stated = Reading(ROLE, "added", value, True, rights="permitted", source_id=source)
    return replace(company, readings=(*company.readings, stated))


def _flags(owner: Owner, name: str) -> tuple[Any, Any]:
    (row,) = (item for item in owner.site.created(COMPANIES) if item["name"] == name)
    return row["is_manufacturer"], row["is_supplier"]


def _count(owner: Owner) -> tuple[int, int]:
    return len(owner.site.created(PARTS)), len(owner.site.created(OFFERS))


def _blocked(plan: ExportPlan) -> dict[str, str]:
    return {item.resource: item.reason for item in plan.blocked}


def _roles(plan: ExportPlan) -> list[tuple[str, object, object]]:
    return [
        (row.kn_id, item.before, item.after)
        for row in plan.objects
        for item in row.fields
        if item.field_id == ROLE
    ]


@pytest.mark.parametrize(
    "stated", [None, "manufacturer", "distributor", "brand_owner", BOTH], ids=str
)
def test_every_stated_role_lets_one_company_make_and_sell(owner: Owner, stated: object) -> None:
    company = _company(name="Both")
    snapshot = _catalogue(company if stated is None else _role(company, stated))
    plan = owner.plan(snapshot)
    assert plan.blocked == () and _roles(plan) == [(MAKER, None, BOTH)]
    result = owner.apply(plan)
    assert result.changed == () and ROLE in _written(result)
    assert _flags(owner, "Both") == (True, True) and _count(owner) == (1, 1)
    owner.site.requests.clear()
    assert owner.apply(plan).receipts == () and owner.site.requests == []
    after = owner.plan(snapshot)
    assert (after.objects, after.conflicts, after.blocked) == ((), (), ())


def test_each_company_gets_only_the_flag_that_its_part_needs(owner: Owner) -> None:
    owner.apply(owner.plan(_two({"role": "distributor"})))
    assert _flags(owner, "Maker") == (True, True)
    assert _flags(owner, "Seller") == (False, True)


def test_a_company_that_an_earlier_plan_created_gets_the_flag_before_its_part(
    owner: Owner,
) -> None:
    company = _company(name="Maker")
    owner.apply(owner.plan(_kn(company)))
    assert _flags(owner, "Maker") == (False, False)
    # Later the audience may read no field of the company, so only the part asks for the update.
    plan = owner.plan(_catalogue(replace(company, readings=())))
    assert _roles(plan) == [(MAKER, None, BOTH)] and plan.blocked == ()
    owner.apply(plan)
    assert _count(owner) == (1, 1)


def test_a_company_of_the_owner_without_a_flag_is_bound_and_flagged(owner: Owner) -> None:
    owner.site.objects[COMPANIES][9] = {
        "pk": 9,
        "name": "Maker",
        "is_manufacturer": False,
        "is_supplier": True,
    }
    plan = owner.plan(_catalogue(_company(name="Maker", website="https://maker.example")))
    assert _roles(plan) == [(MAKER, "distributor", "manufacturer")]
    owner.apply(plan)
    assert _flags(owner, "Maker") == (True, True) and _count(owner) == (1, 1)


def _removed(owner: Owner, wrote: str) -> Snapshot:
    """The owner cleared the flag of the maker. The next plan has a new part of it."""
    company = _company(name="Maker")
    if wrote == "kn":
        owner.apply(owner.plan(_kn(_company(name="Maker", role="manufacturer"))))
    else:
        owner.apply(owner.plan(_kn(company)))
    owner.row()["is_manufacturer"] = False
    owner.row()["is_supplier"] = True
    if wrote == "parts":
        owner.site.objects[PARTS][70] = {"pk": 70, "MPN": "OLD", "manufacturer": owner.row()["pk"]}
    if wrote == "import":
        owner.stated = {MAKER: frozenset({"manufacturer"})}
    if wrote == "claim":
        company = _role(company, "manufacturer", SOURCE)
    return _catalogue(company)


@pytest.mark.parametrize("wrote", ["kn", "parts", "import", "claim"])
def test_a_flag_that_the_owner_removed_is_a_conflict_until_a_decision(
    owner: Owner, wrote: str
) -> None:
    snapshot = _removed(owner, wrote)
    plan = owner.plan(snapshot)
    assert _conflicts(plan) == [(ROLE, "manufacturer", "distributor")]
    assert _blocked(plan)["manufacturer_part"] == NO_MAKER
    assert plan.objects == ()
    owner.apply(plan)
    assert owner.row()["is_manufacturer"] is False and _count(owner)[1] == 0
    (candidate,) = owner.opened[0].candidates
    owner.verdicts = {candidate: Verdict("decision", accepted=True)}
    accepted = owner.plan(snapshot)
    assert (accepted.objects, accepted.conflicts) == ((), ())
    assert _blocked(accepted)["manufacturer_part"] == NO_MAKER
    owner.verdicts = {candidate: Verdict("decision", accepted=False)}
    rejected = owner.plan(snapshot)
    assert rejected.blocked == () and rejected.conflicts == ()
    owner.apply(rejected)
    assert _flags(owner, "Maker") == (True, True)
    assert owner.site.created(OFFERS)


def test_one_removed_flag_does_not_hold_back_the_other_one(owner: Owner) -> None:
    owner.apply(owner.plan(_kn(_company(name="Both", role="distributor"))))
    owner.row()["is_supplier"] = False
    snapshot = _catalogue(_company(name="Both"))
    plan = owner.plan(snapshot)
    assert _roles(plan) == [(MAKER, None, "manufacturer")]
    assert _conflicts(plan) == [(ROLE, "distributor", None)]
    assert _blocked(plan) == {"supplier_part": NO_SELLER}
    owner.apply(plan)
    assert _flags(owner, "Both") == (True, False) and _count(owner) == (1, 0)
    # The conflict is asked again beside the flag that KN has set since, and can be decided.
    owner.apply(owner.plan(snapshot))
    (candidate,) = owner.opened[0].candidates
    owner.verdicts = {candidate: Verdict("decision", accepted=False)}
    owner.apply(owner.plan(snapshot))
    assert _flags(owner, "Both") == (True, True) and _count(owner) == (1, 1)


def test_a_flag_written_before_the_last_one_is_still_known_as_removed(owner: Owner) -> None:
    owner.apply(owner.plan(_kn(_company(name="Maker", role="manufacturer"))))
    owner.row()["is_manufacturer"] = False
    wanted = _kn(_company(name="Maker", role="distributor"))
    owner.apply(owner.plan(wanted))
    (candidate,) = owner.opened[0].candidates
    owner.verdicts = {candidate: Verdict("decision", accepted=False)}
    owner.apply(owner.plan(wanted))
    assert _flags(owner, "Maker") == (False, True)
    plan = owner.plan(_catalogue(_company(name="Maker", role="distributor")))
    assert _conflicts(plan) == [(ROLE, "manufacturer", "distributor")]
    assert _blocked(plan)["manufacturer_part"] == NO_MAKER


def test_a_flag_that_was_removed_before_its_company_was_bound_is_not_set(owner: Owner) -> None:
    owner.site.objects[COMPANIES][9] = {"pk": 9, "name": "Maker", "is_supplier": True}
    owner.site.objects[PARTS][70] = {"pk": 70, "MPN": "OLD", "manufacturer": 9}
    snapshot = _catalogue(_company(name="Maker", website="https://maker.example"))
    plan = owner.plan(snapshot)
    assert _roles(plan) == [] and _blocked(plan)["manufacturer_part"] == NO_MAKER
    # A review needs the binding, which this plan writes with the website.
    owner.apply(plan)
    assert _conflicts(owner.plan(snapshot)) == [(ROLE, "manufacturer", "distributor")]


def test_a_blocked_part_gives_no_flag_and_stops_no_other_object(owner: Owner) -> None:
    owner.apply(owner.plan(_kn(_company(name="Maker", role="manufacturer"))))
    owner.row()["is_manufacturer"] = False
    plan = owner.plan(_two())
    # The offer waits for its manufacturer part, so the seller needs no flag yet.
    assert _roles(plan) == [] and [item.kn_id for item in plan.objects] == [SELLER]
    owner.apply(plan)
    assert _flags(owner, "Seller") == (False, False) and _count(owner) == (0, 0)


def test_a_part_that_exists_needs_no_flag_for_an_update(owner: Owner) -> None:
    owner.apply(owner.plan(_described("first")))
    owner.row().update(is_manufacturer=False, is_supplier=False)
    plan = owner.plan(_described("second"))
    assert (plan.blocked, plan.conflicts, _roles(plan)) == ((), (), [])
    result = owner.apply(plan)
    assert _written(result) == {"part.description_long"} and result.changed == ()


def test_part_creation_that_is_off_gives_no_flag() -> None:
    plan = _plan(_catalogue(_company(name="Maker")))
    assert _roles(plan) == []
    assert _blocked(plan)["manufacturer_part"] == "no bound part; part creation is off"


@pytest.mark.parametrize(("flags", "written"), [(None, False), (BOTH, True)])
def test_a_flag_that_the_counterpart_owns_is_never_set(flags: object, written: bool) -> None:
    owners = tuple(
        replace(row, owner="counterpart") if row.field_id == ROLE else row
        for row in _adapter().field_owners(INSTANCE, "owner_private")
    )
    values = {"organization.name": "Maker", **({ROLE: flags} if flags else {})}
    plan = _plan(
        _catalogue(_company(name="Maker", role="manufacturer")),
        PROFILE,
        owners=owners,
        bindings=(_binding("company", "core.organization", MAKER, "9"),),
        remotes=(Remote("company", "9", values),),
    )
    assert _roles(plan) == [] and plan.conflicts == ()
    assert ("supplier_part" in {item.resource for item in plan.objects}) is written
    assert _blocked(plan).get("manufacturer_part") == (None if written else NO_MAKER)


@pytest.mark.parametrize("stated", [True, False], ids=["named", "no-field"])
def test_a_bound_company_that_is_gone_blocks_its_parts(owner: Owner, stated: bool) -> None:
    company = _company(name="Maker", website="https://maker.example")
    owner.apply(owner.plan(_kn(company)))
    owner.site.objects[COMPANIES].clear()
    # A company of the same name is another object until an import has ended the binding.
    owner.site.objects[COMPANIES][9] = {"pk": 9, "name": "Maker", "is_manufacturer": True}
    plan = owner.plan(_catalogue(company if stated else replace(company, readings=())))
    assert plan.objects == () and plan.conflicts == ()
    blocked = _blocked(plan)
    assert blocked["manufacturer_part"] == "missing part.manufacturer"
    assert blocked.get("company") == (GONE if stated else None)


def test_a_price_break_and_a_parameter_name_the_flag_that_their_offer_lacks(owner: Owner) -> None:
    owner.apply(owner.plan(_two()))
    row = owner.site.created(OFFERS)[0]
    owner.site.objects[OFFERS].clear()
    assert row["supplier"] == 2
    owner.site.objects[COMPANIES][2]["is_supplier"] = False
    other = _offer_snapshot(
        tuple(
            Reading(name, "added", value, True, conditions={"q": "1"}, rights="permitted")
            for name, value in {
                "price.quantity": "1",
                "price.unit_price": "2",
                "price.currency": "USD",
            }.items()
        )
    )
    new = kn("e3")
    offer = replace(_two().objects[-1], kn_id=new, readings=())
    price = replace(other.observations[0], subject_kn_id=new)
    rating = ObservationSnapshot(
        "core.parameter_observation",
        new,
        "core.supplier_offer",
        (Reading("parameter.raw_value", "added", "3", True, rights="permitted"),),
    )
    snapshot = replace(_two(), objects=(*_two().objects[:-1], offer), observations=(price, rating))
    plan = owner.plan(snapshot)
    assert {item.reason for item in plan.blocked} == {NO_SELLER}
    assert {item.resource for item in plan.blocked} == {"supplier_price_break", "parameter"}
    assert _conflicts(plan) == [(ROLE, "distributor", None)] and plan.objects == ()


def test_a_changed_manufacturer_gets_its_flag_or_keeps_the_old_reference(owner: Owner) -> None:
    snapshot = _described("text")
    owner.apply(owner.plan(snapshot))
    wanted = _with_other_maker(snapshot)
    plan = owner.plan(wanted)
    owner.apply(plan)
    assert _flags(owner, "Other Maker") == (True, False)
    owner.site.objects[COMPANIES][1]["is_manufacturer"] = False
    back = owner.plan(replace(snapshot, objects=(*snapshot.objects, wanted.objects[1])))
    assert back.blocked == (Blocked("manufacturer_part", PART, "", NO_MAKER),)
    assert _conflicts(back) == [(ROLE, "manufacturer", "distributor")]
    owner.apply(back)
    assert owner.row(PARTS)["manufacturer"] != 1


def test_a_flag_removed_after_the_plan_leaves_only_its_parts_unwritten(owner: Owner) -> None:
    owner.apply(owner.plan(_kn(_company(name="Maker", role="manufacturer"))))
    snapshot = _two({"role": "manufacturer"})
    extra = _company("c4", name="Extra", website="https://extra.example")
    plan = owner.plan(replace(snapshot, objects=(*snapshot.objects, extra)))
    assert plan.blocked == ()
    owner.row()["is_manufacturer"] = False
    result = owner.apply(plan)
    assert _fields(result) == [("1", ROLE)]
    assert [(item.resource, item.kn_id) for item in result.left] == [
        ("manufacturer_part", PART),
        ("supplier_part", OFFER),
    ]
    assert _count(owner) == (0, 0)
    assert _flags(owner, "Extra") == (False, False)
    again = owner.apply(plan)
    assert (again.receipts, again.left) == ((), result.left)
    after = owner.plan(snapshot)
    assert _conflicts(after) == [(ROLE, "manufacturer", None)]
    assert _blocked(after)["manufacturer_part"] == NO_MAKER


def test_a_changed_reference_is_kept_when_its_company_lost_the_flag_after_the_plan(
    owner: Owner,
) -> None:
    snapshot = _with_other_maker(_described("text"))
    owner.apply(owner.plan(_described("text")))
    owner.apply(owner.plan(_kn(_company("b4", name="Other Maker", role="manufacturer"))))
    plan = owner.plan(snapshot)
    owner.site.objects[COMPANIES][5]["is_manufacturer"] = False
    result = owner.apply(plan)
    assert ("5", ROLE) in _fields(result)
    assert (str(owner.row(PARTS)["pk"]), "part.manufacturer") in _fields(result)
    assert owner.row(PARTS)["manufacturer"] == 1


@pytest.mark.parametrize("shape", ["bound", "new"])
def test_the_estimate_counts_the_flag_requests(owner: Owner, shape: str) -> None:
    if shape == "bound":
        owner.apply(owner.plan(_kn(_company(name="Maker"))))
    plan = owner.plan(_catalogue(_company(name="Maker")))
    owner.site.requests.clear()
    owner.apply(plan)
    assert plan.estimate["total"] == len(owner.site.requests) + 2


def test_a_later_role_keeps_an_earlier_flag_as_a_value_of_kn(owner: Owner) -> None:
    """Else the next import would read the first flag as a role that the owner stated."""
    owner.apply(owner.plan(_kn(_company(name="A", role="manufacturer"))))
    plan = owner.plan(_kn(_company(name="A", role="distributor")))
    assert _roles(plan) == [(MAKER, "manufacturer", BOTH)]
    result = owner.apply(plan)
    (receipt,) = result.receipts
    assert receipt.written is not None and json.loads(receipt.written.value) == BOTH


def test_a_flag_that_the_owner_added_is_not_claimed_as_a_value_of_kn(owner: Owner) -> None:
    owner.apply(owner.plan(_kn(_company(name="A"))))
    owner.row()["is_supplier"] = True
    plan = owner.plan(_kn(_company(name="A", role="manufacturer")))
    assert _roles(plan) == [(MAKER, "distributor", "manufacturer")]
    owner.apply(plan)
    assert _flags(owner, "A") == (True, True)


def test_a_field_that_the_owner_emptied_before_the_next_import_stays_empty(owner: Owner) -> None:
    """KN has the value only from this instance, which no longer states it."""
    owner.apply(owner.plan(_kn(_company(name="A"))))
    stated = Reading(WEBSITE, "added", "https://a.example", True, rights="permitted")
    company = _company(name="A")

    def plan(source: str) -> ExportPlan:
        reading = replace(stated, source_id=source)
        return owner.plan(_kn(replace(company, readings=(*company.readings, reading))))

    assert _conflicts(plan(SOURCE)) == [(WEBSITE, "https://a.example", None)]
    assert plan(SOURCE).objects == ()
    assert plan("microelectronics:other").conflicts == ()
