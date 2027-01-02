"""A part that a plan writes gives its company the role flag without which InvenTree refuses it."""

from dataclasses import replace
from typing import Any

import pytest

from kn.interchange.export.model import ObjectSnapshot, Reading, Snapshot
from kn.interchange.inventree.export.left_out import NO_FLAG
from kn.interchange.inventree.export.model import GONE, ExportPlan, Undecided
from kn.interchange.inventree.export.review import Verdict
from kn.interchange.inventree.export.shapes import Remote
from tests.interchange.builders import evident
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
    _plan,
)
from tests.interchange.ledger_fixture import kn
from tests.organization_roles import BRAND_OWNER, DISTRIBUTOR, MANUFACTURER

__all__ = ["owner"]
PARTS, OFFERS = "/api/company/part/manufacturer/", "/api/company/part/"
MAKER, SELLER, PART, OFFER = kn("b1"), kn("b4"), kn("b2"), kn("b3")
BOTH = [MANUFACTURER, DISTRIBUTOR]
NO_MAKER = "the company has no role flag for part.manufacturer"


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


def _role(company: ObjectSnapshot, *values: str, source: str | None = None) -> ObjectSnapshot:
    stated = (
        Reading(ROLE, "added", value, True, rights="permitted", source_id=source, member=True)
        for value in values
    )
    return replace(company, readings=(*company.readings, *stated))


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
    "stated", [(), (MANUFACTURER,), (DISTRIBUTOR,), (BRAND_OWNER,), BOTH], ids=str
)
def test_every_stated_role_lets_one_company_make_and_sell(
    owner: Owner, stated: tuple[str, ...]
) -> None:
    snapshot = _catalogue(_role(_company(name="Both"), *stated))
    plan = owner.plan(snapshot)
    assert plan.blocked == () and _roles(plan) == [(MAKER, None, BOTH)]
    result = owner.apply(plan)
    assert result.changed == () and ROLE in _written(result)
    assert _flags(owner, "Both") == (True, True) and _count(owner) == (1, 1)
    owner.site.requests.clear()
    assert owner.apply(plan).receipts == () and owner.site.requests == []
    after = owner.plan(snapshot)
    assert (after.objects, after.conflicts, after.blocked) == ((), (), ())


def test_each_role_of_a_company_sets_its_flag_without_a_part(owner: Owner) -> None:
    snapshot = _kn(_role(_company(name="Both"), *BOTH, BRAND_OWNER))
    plan = owner.plan(snapshot)
    assert _roles(plan) == [(MAKER, None, BOTH)]
    left = Undecided("core.organization", MAKER, ROLE, NO_FLAG)
    assert plan.undecided == (left,)
    owner.apply(plan)
    assert _flags(owner, "Both") == (True, True)
    owner.site.requests.clear()
    assert owner.apply(plan).receipts == () and owner.site.requests == []
    after = owner.plan(snapshot)
    assert (after.objects, after.conflicts, after.undecided) == ((), (), (left,))


def test_a_second_role_sets_only_the_flag_that_is_missing(owner: Owner) -> None:
    owner.apply(owner.plan(_kn(_role(_company(name="A"), DISTRIBUTOR))))
    plan = owner.plan(_kn(_role(_company(name="A"), *BOTH)))
    owner.apply(plan)
    assert _flags(owner, "A") == (True, True)
    assert owner.plan(_kn(_role(_company(name="A"), *BOTH))).objects == ()


def test_each_company_gets_only_the_flag_that_its_part_needs(owner: Owner) -> None:
    owner.apply(owner.plan(_two({"role": DISTRIBUTOR})))
    assert _flags(owner, "Maker") == (True, True)
    assert _flags(owner, "Seller") == (False, True)


def _removed(owner: Owner, wrote: str) -> Snapshot:
    """The owner cleared the flag of the maker. The next plan has a new part of it."""
    company = _company(name="Maker")
    if wrote == "kn":
        owner.apply(owner.plan(_kn(_company(name="Maker", role=MANUFACTURER))))
    else:
        owner.apply(owner.plan(_kn(company)))
    owner.row()["is_manufacturer"] = False
    owner.row()["is_supplier"] = True
    if wrote == "parts":
        owner.site.objects[PARTS][70] = {"pk": 70, "MPN": "OLD", "manufacturer": owner.row()["pk"]}
    if wrote == "import":
        owner.stated = {MAKER: frozenset({MANUFACTURER})}
    if wrote == "claim":
        company = _role(company, MANUFACTURER, source=SOURCE)
    return _catalogue(company)


@pytest.mark.parametrize("wrote", ["kn", "parts", "import", "claim"])
def test_a_flag_that_the_owner_removed_is_a_conflict_until_a_decision(
    owner: Owner, wrote: str
) -> None:
    snapshot = _removed(owner, wrote)
    plan = owner.plan(snapshot)
    assert _conflicts(plan) == [(ROLE, MANUFACTURER, DISTRIBUTOR)]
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


def test_a_blocked_part_gives_no_flag_and_stops_no_other_object(owner: Owner) -> None:
    owner.apply(owner.plan(_kn(_company(name="Maker", role=MANUFACTURER))))
    owner.row()["is_manufacturer"] = False
    plan = owner.plan(_two())
    # The offer waits for its manufacturer part, so the seller needs no flag yet.
    assert _roles(plan) == [] and [item.kn_id for item in plan.objects] == [SELLER]
    owner.apply(plan)
    assert _flags(owner, "Seller") == (False, False) and _count(owner) == (0, 0)


@pytest.mark.parametrize(("flags", "written"), [(None, False), (BOTH, True)])
def test_a_flag_that_the_counterpart_owns_is_never_set(flags: object, written: bool) -> None:
    owners = tuple(
        replace(row, owner="counterpart") if row.field_id == ROLE else row
        for row in _adapter().field_owners(INSTANCE, "owner_private")
    )
    values = {"organization.name": "Maker", **({ROLE: flags} if flags else {})}
    plan = _plan(
        _catalogue(_company(name="Maker", role=MANUFACTURER)),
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


def test_a_flag_removed_after_the_plan_leaves_only_its_parts_unwritten(owner: Owner) -> None:
    owner.apply(owner.plan(_kn(_company(name="Maker", role=MANUFACTURER))))
    snapshot = _two({"role": MANUFACTURER})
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
    assert _conflicts(after) == [(ROLE, MANUFACTURER, None)]
    assert _blocked(after)["manufacturer_part"] == NO_MAKER


def test_a_flag_that_the_owner_added_is_not_claimed_as_a_value_of_kn(owner: Owner) -> None:
    owner.apply(owner.plan(_kn(_company(name="A"))))
    owner.row()["is_supplier"] = True
    plan = owner.plan(_kn(_company(name="A", role=MANUFACTURER)))
    assert _roles(plan) == [(MAKER, DISTRIBUTOR, MANUFACTURER)]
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
