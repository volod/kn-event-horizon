"""An object that InvenTree refuses is named and left out, and every other object is written."""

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
from kn.interchange.inventree.export.model import NAME_TAKEN, OWNER_VALUE
from tests.interchange.inventree.test_company_roles import OFFERS, PARTS, _two
from tests.interchange.inventree.test_gone_observations import (
    PARAMETERS,
    TEMPLATES,
    _bindings,
    _delete,
)
from tests.interchange.inventree.test_parameter_details import QUALIFIER, _known
from tests.interchange.inventree.test_parameter_places import (
    HOT,
    PLAIN,
    _data,
    _own_template,
    _reading,
    _reasons,
)
from tests.interchange.inventree.test_plan_reads import Commands, _with_other_maker, commands
from tests.interchange.inventree.test_stale_edits import (
    BREAKS,
    COMPANIES,
    WEBSITE,
    Owner,
    _company,
    _described,
    _fields,
    _kn,
    _prices,
    owner,
)
from tests.interchange.inventree.test_write_export import _session
from tests.interchange.ledger_fixture import kn

__all__ = ["commands", "owner"]
LOCKED = {"non_field_errors": ["Cannot modify parameters of a locked part"]}
OTHER = "electrical.other"


def _refused(result: ApplyResult) -> list[tuple[str, tuple[str, ...]]]:
    return [(item.resource, item.fields) for item in result.refused]


def _waiting(result: ApplyResult) -> list[str]:
    return [item.resource for item in result.waiting]


def _writes(owner: Owner) -> Counter[tuple[str, str]]:
    return Counter(item for item in owner.site.requests if item[0] in {"POST", "PATCH"})


def _again(owner: Owner, plan: object) -> tuple[ApplyResult, Counter[tuple[str, str]]]:
    """The same plan once more, and the writes that it sends."""
    owner.site.requests.clear()
    return owner.apply(plan), _writes(owner)  # type: ignore[arg-type]


def _log(owner: Owner) -> CreateLog:
    return CreateLog(_session(owner.data).journal.path.parent)


def _volts() -> Snapshot:
    """A reading with a unit that the instance does not know, and one that it takes."""
    return _known(_reading("230", PLAIN, unit="VAC"), _reading("7", PLAIN | HOT, field=OTHER))


def test_a_refused_template_leaves_out_its_parameters_alone(owner: Owner) -> None:
    plan = owner.plan(_volts())
    result = owner.apply(plan)
    assert _refused(result) == [("parameter_template", ("units",))]
    assert _waiting(result) == ["parameter"]
    assert _data(owner) == ["7"] and len(owner.site.created(COMPANIES)) == 1
    assert {item.outcome for item in result.receipts} == {"read_back_equal"}
    assert not _log(owner).started("parameter_template", "", "electrical.vcc")
    again, writes = _again(owner, plan)
    assert (_refused(again), _waiting(again)) == (_refused(result), _waiting(result))
    assert again.receipts == () and writes == {("POST", TEMPLATES): 1}
    # The owner adds the unit to the registry of the instance.
    owner.site.units.add("VAC")
    last, writes = _again(owner, plan)
    assert (last.refused, last.waiting) == ((), ())
    assert sorted(map(str, _data(owner))) == ["230", "7"]
    assert (writes["POST", TEMPLATES], writes["POST", PARAMETERS]) == (1, 1)
    after = owner.plan(_volts())
    assert (after.objects, after.conflicts, after.blocked) == ((), (), ())


@pytest.mark.parametrize("rule", [{"choices": "5, 7"}, {"unique": True}], ids=["choices", "unique"])
def test_a_value_that_a_changed_template_does_not_take_is_refused_alone(
    owner: Owner, rule: dict[str, object]
) -> None:
    owner.apply(owner.plan(_known(_reading("5", PLAIN))))
    owner.site.created(TEMPLATES)[0].update(rule)
    raw = "9" if "choices" in rule else "5"
    other = replace(_reading(raw, PLAIN), subject_kn_id=kn("b4"))
    base = _known(_reading("5", PLAIN), other, _reading("3", PLAIN | HOT, field=OTHER))
    plan = owner.plan(replace(base, objects=(*base.objects, _company("b4", name="Other"))))
    result = owner.apply(plan)
    assert _refused(result) == [("parameter", ("data",))] and result.waiting == ()
    assert _data(owner) == ["5", "3"] and len(owner.site.created(COMPANIES)) == 2
    assert _again(owner, plan)[1] == {("POST", PARAMETERS): 1}


def test_a_refused_value_keeps_the_details_of_the_old_one(owner: Owner) -> None:
    owner.apply(owner.plan(_known(_reading("5", PLAIN, qualifier="absolute_maximum"))))
    (template,) = owner.site.created(TEMPLATES)
    template["choices"] = "5, 7"
    (key,) = owner.site.objects[PARAMETERS]
    before = dict(owner.site.metadata["parameter", key]["fields"])
    wanted = _known(_reading("9", PLAIN, qualifier="recommended_operating"))
    plan = owner.plan(wanted)
    for _ in range(2):
        result, writes = _again(owner, plan)
        assert _refused(result) == [("parameter", ("data",))]
        assert (result.receipts, result.changed) == ((), ())
        assert writes == {("PATCH", f"{PARAMETERS}{key}/"): 1}
        assert _data(owner) == ["5"] and owner.site.metadata["parameter", key]["fields"] == before
    # A new plan still offers the value, and it lands when the owner allows it.
    template["choices"] = "5, 9"
    plan = owner.plan(wanted)
    assert _refused(owner.apply(plan)) == [] and _data(owner) == ["9"]
    assert owner.site.metadata["parameter", key]["fields"][QUALIFIER] == "recommended_operating"
    assert _again(owner, plan)[1] == {}
    after = owner.plan(wanted)
    assert (after.objects, after.conflicts) == ((), ())


def test_an_edit_after_a_refused_update_stays(owner: Owner) -> None:
    owner.apply(owner.plan(_known(_reading("5", PLAIN))))
    (template,) = owner.site.created(TEMPLATES)
    template["choices"] = "5, 7"
    plan = owner.plan(_known(_reading("9", PLAIN)))
    owner.apply(plan)
    owner.row(PARAMETERS)["data"] = "7"
    template["choices"] = ""
    result = owner.apply(plan)
    assert [item[1] for item in _fields(result)] == ["parameter.raw_value"]
    assert _data(owner) == ["7"]


def test_a_stop_after_a_refused_update_loses_no_write(owner: Owner) -> None:
    owner.apply(owner.plan(_kn(_company(name="A", website="https://a.example"))))
    plan = owner.plan(_kn(_company(name="A", website="https://b.example")))
    (key,) = owner.site.objects[COMPANIES]
    owner.site.fail("PATCH", COMPANIES, 400, body={"website": ["Enter a valid URL."]})
    # The read before the write passes, and the read-back after the refusal does not.
    owner.site.fail("GET", f"{COMPANIES}{key}/", 503, skip=1)
    with pytest.raises(ExportError):
        owner.apply(plan)
    result = owner.apply(plan)
    assert (result.refused, result.changed) == ((), ())
    assert {item.field_id for item in result.receipts} == {WEBSITE}
    assert owner.row()["website"] == "https://b.example"


def test_a_refused_company_leaves_out_what_refers_to_it(owner: Owner) -> None:
    owner.site.fail("POST", COMPANIES, 400, body={"name": ["refused"]})
    plan = owner.plan(_two())
    first = next(item.kn_id for item in plan.objects if item.resource == "company")
    result = owner.apply(plan)
    assert [(item.kn_id, item.fields) for item in result.refused] == [(first, ("name",))]
    # The maker is refused, so neither its part nor the offer of that part can be there.
    assert _waiting(result) == ["manufacturer_part", "supplier_part"]
    assert [row["name"] for row in owner.site.created(COMPANIES)] == ["Seller"]
    last, writes = _again(owner, plan)
    assert (last.refused, last.waiting, last.left) == ((), (), ())
    assert writes["POST", COMPANIES] == 1
    assert len(owner.site.created(PARTS)) == len(owner.site.created(OFFERS)) == 1


def test_an_update_that_names_a_refused_company_is_left_out(owner: Owner) -> None:
    owner.apply(owner.plan(_described("first")))
    wanted = _with_other_maker(_described("second"))
    owner.site.fail("POST", COMPANIES, 400, body=["refused"])
    before = dict(owner.row(PARTS))
    plan = owner.plan(wanted)
    result = owner.apply(plan)
    assert _refused(result) == [("company", ())] and _waiting(result) == ["manufacturer_part"]
    assert owner.row(PARTS) == before
    assert owner.apply(plan).waiting == () and owner.row(PARTS) != before


def test_what_names_a_company_whose_update_was_refused_is_written(owner: Owner) -> None:
    base = _described("text")
    owner.apply(owner.plan(_kn(_company(name="Seller"))))
    # The flag that the part needs goes first, and then the new name is refused.
    owner.site.fail("PATCH", COMPANIES, 400, body={"name": ["refused"]}, skip=1)
    wanted = replace(base, objects=(_company(name="Renamed"), *base.objects[1:]))
    result = owner.apply(owner.plan(wanted))
    assert _refused(result) == [("company", ("name",))] and owner.row()["name"] == "Seller"
    assert (result.waiting, result.left, result.changed) == ((), (), ())
    assert len(owner.site.created(PARTS)) == len(owner.site.created(OFFERS)) == 1


def test_a_new_parameter_waits_for_a_refused_unit_of_its_template(owner: Owner) -> None:
    owner.apply(owner.plan(_known(_reading("5", PLAIN, unit=None))))
    other = replace(_reading("230", PLAIN, unit="VAC"), subject_kn_id=kn("b4"))
    base = _known(_reading("5", PLAIN, unit=None), other)
    plan = owner.plan(replace(base, objects=(*base.objects, _company("b4", name="Other"))))
    result = owner.apply(plan)
    assert _refused(result) == [("parameter_template", ("units",))]
    assert _waiting(result) == ["parameter"] and _data(owner) == ["5"]


def test_a_parameter_that_the_owner_enters_after_the_plan_is_refused_and_then_blocked(
    owner: Owner,
) -> None:
    cold = _reading("5", PLAIN, field=OTHER)
    owner.apply(owner.plan(_known(cold)))
    (template,) = owner.site.objects[TEMPLATES]
    company = _company("b4", name="Other")
    other = replace(_reading("7", PLAIN, field=OTHER), subject_kn_id=kn("b4"))
    base = _known(cold, other)
    snapshot = replace(base, objects=(*base.objects, company))
    owner.apply(owner.plan(replace(base, objects=(*base.objects, company), observations=(cold,))))
    plan = owner.plan(snapshot)
    key = owner.site.created(COMPANIES)[1]["pk"]
    row = {"template": template, "model_type": "company.company", "model_id": key, "data": "1"}
    owner.site.objects[PARAMETERS][90] = {**row, "pk": 90}
    assert _refused(owner.apply(plan)) == [("parameter", ())]
    after = owner.plan(snapshot)
    assert after.objects == () and _reasons(after) == [("parameter", OWNER_VALUE)]
    assert _data(owner) == ["5", "1"]


def test_a_template_that_the_owner_enters_after_the_plan_is_refused_and_then_blocked(
    owner: Owner,
) -> None:
    snapshot = _known(_reading("5", PLAIN), _reading("7", PLAIN | HOT, field=OTHER))
    plan = owner.plan(snapshot)
    row = _own_template(owner, "ELECTRICAL.VCC")
    result = owner.apply(plan)
    assert _refused(result) == [("parameter_template", ("name",))]
    assert _waiting(result) == ["parameter"] and _data(owner) == ["7"]
    assert owner.site.objects[TEMPLATES][70] == row
    after = owner.plan(snapshot)
    assert after.objects == () and _reasons(after) == [("parameter", NAME_TAKEN)]


def test_a_refused_create_in_place_of_a_deleted_object_returns_later(owner: Owner) -> None:
    snapshot = _known(_reading("5", PLAIN))
    owner.apply(owner.plan(snapshot))
    old = _delete(owner, "parameter_template")
    owner.site.units.clear()
    plan = owner.plan(snapshot)
    for _ in range(2):
        result = owner.apply(plan)
        assert _refused(result) == [("parameter_template", ("units",))]
        assert (_waiting(result), result.gone) == (["parameter"], ())
    owner.site.units.add("V")
    assert owner.apply(owner.plan(snapshot)).refused == ()
    ended, active = _bindings(owner, "parameter_template")
    assert (ended.counterpart_key, ended.status) == (old, "counterpart_missing")
    assert active.ended_at is None and _data(owner) == ["5"]


@pytest.mark.parametrize("landed", [True, False])
def test_only_a_create_without_an_answer_may_have_landed(owner: Owner, landed: bool) -> None:
    """A create whose reply is lost is looked up. When it is then refused, it is not one of those."""
    key = ("company", kn("b1"), "")
    plan = owner.plan(_kn(_company(name="A")))
    owner.site.fail("POST", COMPANIES, 502, after=landed)
    with pytest.raises(ExportError):
        owner.apply(plan)
    assert _log(owner).keys() == {key} and _log(owner).started(*key)
    owner.site.fail("POST", COMPANIES, 400)
    result, writes = _again(owner, plan)
    assert len(result.refused) == writes["POST", COMPANIES] == int(not landed)
    assert _log(owner).started(*key) is landed
    assert _log(owner).keys() == ({key} if landed else set())
    owner.site.planted.clear()
    owner.apply(plan)
    assert len(owner.site.created(COMPANIES)) == 1 and _log(owner).started(*key)


def test_a_stopped_create_whose_parent_is_gone_is_refused_alone(owner: Owner) -> None:
    """InvenTree answers 400 to a list filter that names an object which it does not have."""
    plan = owner.plan(_prices("0.42"))
    owner.site.fail("POST", BREAKS, 503)
    with pytest.raises(ExportError):
        owner.apply(plan)
    owner.site.delete(OFFERS, owner.row(OFFERS)["pk"])
    # The page of a proxy does not say that the object is not there.
    owner.site.fail("GET", BREAKS, 400, text="<h1>Bad Request (400)</h1>")
    with pytest.raises(ExportError):
        owner.apply(plan)
    result = owner.apply(plan)
    assert _refused(result) == [("supplier_price_break", ("part",))]


def test_a_refused_binding_write_makes_no_second_object(owner: Owner) -> None:
    plan = owner.plan(_described("text"))
    owner.site.fail("PATCH", "/api/metadata/company/", 400, body={"metadata": ["refused"]})
    result = owner.apply(plan)
    assert _refused(result) == [("company", ("metadata",))]
    assert _waiting(result) == ["manufacturer_part", "supplier_part"]
    assert owner.apply(plan).refused == ()
    assert len(owner.site.created(COMPANIES)) == len(owner.site.created(PARTS)) == 1


@pytest.mark.parametrize(
    ("body", "fields"),
    [
        (LOCKED, ()),
        ({"detail": "JSON parse error"}, ()),
        (["no"], ()),
        ({"data": ["7 is secret"], "template": [{"x": "y"}]}, ("data", "template")),
        ({"data": ["no"], "the value 7": ["no"], "": ["no"]}, ("data",)),
    ],
    ids=["locked", "detail", "list", "fields", "values"],
)
def test_a_refusal_names_fields_and_no_value(
    commands: Commands, owner: Owner, body: object, fields: tuple[str, ...]
) -> None:
    snapshot = _known(_reading("7", PLAIN), _reading("3", PLAIN | HOT, field=OTHER))
    owner.site.fail("POST", PARAMETERS, 400, body=body)
    result = commands.applied(commands.planned(snapshot))
    (refused,) = result["refused"]  # type: ignore[misc]
    assert (refused["resource"], refused["kn_id"]) == ("parameter", kn("b1"))
    assert refused["fields"] == fields and result["waiting"] == []
    assert len(owner.site.created(PARAMETERS)) == 1
    text = inventree_result(Translator(), result).splitlines()
    named = (
        f"parameter {refused['kn_id']} {refused['series']}; fields: {', '.join(fields) or 'none'}"
    )
    assert text[1:] == [f"refused by InvenTree: {named}"]
    assert "secret" not in repr(result)


def _no_json(owner: Owner) -> None:
    owner.site.fail("POST", PARAMETERS, 400, text="<h1>Bad Request (400)</h1>")


def _status(status: int) -> Callable[[Owner], None]:
    return lambda owner: owner.site.fail("POST", PARAMETERS, status)


@pytest.mark.parametrize(
    "answer",
    [_no_json, *map(_status, (401, 403, 409, 500))],
    ids=["html", "401", "403", "409", "500"],
)
def test_another_answer_still_ends_the_apply(owner: Owner, answer: Callable[[Owner], None]) -> None:
    plan = owner.plan(_known(_reading("7", PLAIN), _reading("3", PLAIN | HOT, field=OTHER)))
    answer(owner)
    with pytest.raises(ExportError):
        owner.apply(plan)
    assert owner.site.created(PARAMETERS) == []
    assert owner.apply(plan).refused == () and len(owner.site.created(PARAMETERS)) == 2
