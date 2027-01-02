"""InvenTree has one template of a name and one parameter of a template and object."""

from collections.abc import Callable
from dataclasses import replace
from itertools import permutations

import pytest

from kn.interchange.export.model import ObservationSnapshot, Snapshot
from kn.interchange.inventree.export.apply import ApplyResult
from kn.interchange.inventree.export.errors import ExportError
from kn.interchange.inventree.export.model import (
    NAME_TAKEN,
    OWNER_VALUE,
    PLACE_TAKEN,
    TOO_LONG,
    ExportPlan,
)
from kn.interchange.ledger.series import observation_series
from kn.interchange.sync.session import Session
from tests.interchange.inventree.test_gone_observations import (
    PARAMETERS,
    TEMPLATES,
    _bindings,
    _delete,
)
from tests.interchange.inventree.test_parameter_details import (
    CONDITIONS,
    FIELD,
    LIMIT,
    QUALIFIER,
    RAW,
    UNIT,
    _known,
    _observed,
)
from tests.interchange.inventree.test_stale_edits import (
    COMPANIES,
    Owner,
    _company,
    _written,
    owner,
)
from tests.interchange.ledger_fixture import kn

__all__ = ["owner"]
NATIVE_NAME = "parameter.native_name"
HOT: dict[str, object] = {"temperature_k": 398}
COLD: dict[str, object] = {"temperature_k": 233}
PLAIN: dict[str, object] = {"parameter": "Vcc"}
MODEL = "company.company"


def _reading(raw: str, conditions: dict[str, object], **details: object) -> ObservationSnapshot:
    """A reading of `electrical.vcc` on the company. A detail of None is not stated. The parameter name
    in the conditions tells readings apart, and is no condition of the value."""
    names = {"qualifier": QUALIFIER, "unit": UNIT, "field": FIELD, "name": NATIVE_NAME}
    stated = {names[name]: value for name, value in details.items()}
    measured = {name: value for name, value in conditions.items() if name == "temperature_k"}
    return _observed({**stated, CONDITIONS: measured or None}, raw, conditions)


def _named(name: str, suffix: str = "b1", **changes: object) -> ObservationSnapshot:
    """A reading with a native name only, on one of the companies of `_two`."""
    observed = _reading("5", {"parameter": name}, field=None, name=name, **changes)
    return replace(observed, subject_kn_id=kn(suffix))


def _two(*observations: ObservationSnapshot) -> Snapshot:
    companies = (_company("b1", name="Seller"), _company("b4", name="Other"))
    return replace(_known(*observations), objects=companies)


def _own_template(owner: Owner, called: str, **values: object) -> dict[str, object]:
    row = {"pk": 70, "name": called, "units": "V", "model_type": MODEL, "choices": "", **values}
    owner.site.objects[TEMPLATES][70] = row
    return dict(row)


def _reasons(plan: ExportPlan) -> list[tuple[str, str]]:
    return [(item.resource, item.reason) for item in plan.blocked]


def _data(owner: Owner) -> list[object]:
    return [row["data"] for row in owner.site.created(PARAMETERS)]


def _settled(owner: Owner, snapshot: Snapshot, blocked: list[tuple[str, str]]) -> None:
    """The next plan writes nothing and still names what is left out."""
    again = owner.plan(snapshot)
    assert (again.objects, again.conflicts, _reasons(again)) == ((), (), blocked)


def _clean(result: ApplyResult) -> set[str]:
    assert (result.changed, result.left, result.gone) == ((), (), ())
    return _written(result)


@pytest.mark.parametrize("name", ["electrical.vcc", "Electrical.VCC"])
def test_a_template_name_of_the_owner_blocks_its_readings_alone(owner: Owner, name: str) -> None:
    row = _own_template(owner, name)
    snapshot = _known(_reading("5", PLAIN), _reading("7", PLAIN | HOT, field="electrical.other"))
    plan = owner.plan(snapshot)
    assert _reasons(plan) == [("parameter", NAME_TAKEN)]
    assert _clean(owner.apply(plan))
    assert _data(owner) == ["7"] and len(owner.site.created(COMPANIES)) == 1
    assert owner.site.objects[TEMPLATES][70] == row
    assert (str(MODEL), 70) not in owner.site.metadata
    _settled(owner, snapshot, [("parameter", NAME_TAKEN)])


@pytest.mark.parametrize(
    "other",
    [
        {"units": "mV"},
        {"units": ""},
        {"model_type": "part.part"},
        {"model_type": None},
        {"choices": "3, 5"},
        {"checkbox": True},
        {"name": "ELECTRICAL.VCC"},
    ],
    ids=str,
)
def test_another_template_in_place_of_a_deleted_one_blocks_the_reading(
    owner: Owner, other: dict[str, object]
) -> None:
    snapshot = _known(_observed(LIMIT))
    owner.apply(owner.plan(snapshot))
    _delete(owner, "parameter_template")
    _own_template(owner, "electrical.vcc", **other)
    wanted = replace(snapshot, objects=(*snapshot.objects, _company("e1", name="New")))
    plan = owner.plan(wanted)
    assert _reasons(plan) == [("parameter", NAME_TAKEN)]
    _clean(owner.apply(plan))
    assert _data(owner) == [] and len(owner.site.created(COMPANIES)) == 2
    _settled(owner, wanted, [("parameter", NAME_TAKEN)])
    # The owner gives the name back.
    owner.site.objects[TEMPLATES].clear()
    _clean(owner.apply(owner.plan(wanted)))
    assert _data(owner) == ["5"]
    _settled(owner, wanted, [])


@pytest.mark.parametrize("order", list(permutations(range(4))))
def test_one_reading_takes_the_place_and_the_others_are_named(
    owner: Owner, order: tuple[int, ...]
) -> None:
    readings = (
        _reading("9", PLAIN, qualifier="absolute_maximum"),
        _reading("6", PLAIN | {"kind": "range"}, qualifier="recommended_operating"),
        _reading("5", HOT, qualifier="declared"),
        _reading("4", COLD),
    )
    snapshot = _known(*(readings[index] for index in order))
    plan = owner.plan(snapshot)
    taken = ("parameter", PLACE_TAKEN)
    assert _reasons(plan) == [taken] * 3
    assert len({item.series for item in plan.blocked}) == 3
    _clean(owner.apply(plan))
    assert _data(owner) == [_raw(min(readings[2:], key=_series))]
    _settled(owner, snapshot, [taken] * 3)


def _series(observed: ObservationSnapshot) -> str:
    return observation_series(observed.readings[0].conditions or {})


def _raw(observed: ObservationSnapshot) -> object:
    return next(item.value for item in observed.readings if item.field_id == RAW)


def test_a_reading_that_has_the_place_keeps_it(owner: Owner) -> None:
    limit = _reading("9", PLAIN, qualifier="absolute_maximum")
    owner.apply(owner.plan(_known(limit)))
    better = _known(_reading("5", HOT), limit)
    _settled(owner, better, [("parameter", PLACE_TAKEN)])
    # It also returns when the owner deleted it.
    _delete(owner, "parameter")
    _clean(owner.apply(owner.plan(better)))
    assert _data(owner) == ["9"]
    # A changed value of the reading in place is still an update.
    changed = _known(_reading("5", HOT), _reading("8", PLAIN, qualifier="absolute_maximum"))
    _clean(owner.apply(owner.plan(changed)))
    assert _data(owner) == ["8"]


@pytest.mark.parametrize("bound", [True, False], ids=["bound", "found-by-name"])
def test_a_parameter_that_the_owner_entered_stays(owner: Owner, bound: bool) -> None:
    first = _named("Rating", "b1")
    base = _two(first)
    owner.apply(owner.plan(base if bound else replace(base, objects=base.objects[:1])))
    if not bound:
        owner.site.objects[COMPANIES][60] = {"pk": 60, "name": "Other"}
    other = next(row["pk"] for row in owner.site.created(COMPANIES) if row["name"] == "Other")
    template = owner.row(TEMPLATES)["pk"]
    entered = {"pk": 80, "template": template, "model_type": MODEL, "model_id": other, "data": "1"}
    owner.site.objects[PARAMETERS][80] = dict(entered)
    snapshot = _two(first, _named("Rating", "b4"))
    plan = owner.plan(snapshot)
    assert [(item.kn_id, item.reason) for item in plan.blocked] == [(kn("b4"), OWNER_VALUE)]
    _clean(owner.apply(plan))
    assert owner.site.objects[PARAMETERS][80] == entered
    _settled(owner, snapshot, [("parameter", OWNER_VALUE)])


def _lose_the_reply(owner: Owner, _: pytest.MonkeyPatch, endpoint: str) -> None:
    owner.site.fail("POST", endpoint, 502, after=True)


def _lose_the_binding(_: Owner, patch: pytest.MonkeyPatch, endpoint: str) -> None:
    resource = {PARAMETERS: "parameter", TEMPLATES: "parameter_template"}[endpoint]
    real = Session.bind

    def stop(self: Session, row: object) -> None:
        if getattr(row, "resource", "") == resource:
            raise ConnectionError("stopped")
        real(self, row)  # type: ignore[arg-type]

    patch.setattr(Session, "bind", stop)


@pytest.mark.parametrize("endpoint", [PARAMETERS, TEMPLATES])
@pytest.mark.parametrize("stop", [_lose_the_reply, _lose_the_binding])
def test_a_new_plan_takes_what_a_stopped_create_made(
    owner: Owner,
    monkeypatch: pytest.MonkeyPatch,
    endpoint: str,
    stop: Callable[[Owner, pytest.MonkeyPatch, str], None],
) -> None:
    """Also when a reading arrives that would have gone first."""
    limit = _reading("9", PLAIN, qualifier="absolute_maximum")
    with monkeypatch.context() as patch:
        stop(owner, patch, endpoint)
        with pytest.raises((ExportError, ConnectionError)):
            owner.apply(owner.plan(_known(limit)))
    started = endpoint == PARAMETERS
    snapshot = _known(limit, _reading("5", HOT)) if started else _known(limit)
    left = [("parameter", PLACE_TAKEN)] if started else []
    plan = owner.plan(snapshot)
    assert _reasons(plan) == left
    _clean(owner.apply(plan))
    assert _data(owner) == ["9"] and len(owner.site.created(TEMPLATES)) == 1
    for resource in ("parameter", "parameter_template"):
        assert [row.ended_at for row in _bindings(owner, resource)] == [None]
    _settled(owner, snapshot, left)


@pytest.mark.parametrize(
    ("first", "reason"),
    [
        (_observed({}, None, PLAIN), "missing parameter.raw_value"),
        (_reading("about five", PLAIN), "parameter.raw_value incompatible with parameter.unit"),
        (_reading("5" * 501, PLAIN), TOO_LONG + "parameter.raw_value"),
    ],
    ids=["missing", "unit", "long"],
)
def test_a_reading_that_cannot_be_written_takes_no_place(
    owner: Owner, first: ObservationSnapshot, reason: str
) -> None:
    snapshot = _known(first, _reading("9", HOT, qualifier="absolute_maximum"))
    plan = owner.plan(snapshot)
    assert _reasons(plan) == [("parameter", reason)]
    _clean(owner.apply(plan))
    assert _data(owner) == ["9"]
    _settled(owner, snapshot, [("parameter", reason)])
