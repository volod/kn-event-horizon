"""The qualifier, the conditions and the limits of a parameter travel in its metadata."""

import json
from collections.abc import Callable
from dataclasses import replace

import pytest

from kn.evidence.ranking import Audience
from kn.interchange.export.model import ObservationSnapshot, Reading, Snapshot
from kn.interchange.inventree.export.errors import ExportError
from kn.interchange.inventree.export.model import ExportPlan
from kn.interchange.inventree.export.profile import ExportProfile
from kn.interchange.inventree.losses import METADATA, NOT_REPRESENTABLE, counts, loss_report
from kn.interchange.load import load
from tests.interchange.inventree.test_stale_edits import (
    Owner,
    _conflicts,
    _fields,
    _written,
    owner,
)
from tests.interchange.inventree.test_write_export import (
    ROOT,
    SOURCE,
    _adapter,
    _offer_snapshot,
    _plan,
)

__all__ = ["owner"]
PARAMETERS = "/api/parameter/"
RAW, UNIT, FIELD = "parameter.raw_value", "parameter.unit", "parameter.field_id"
QUALIFIER, CONDITIONS = "parameter.qualifier", "parameter.conditions"
LIMIT: dict[str, object] = {
    QUALIFIER: "absolute_maximum",
    CONDITIONS: {"temperature_k": 298.15, "supply": {"unit": "V", "value": "3.30"}},
    "parameter.max": "5",
    "parameter.normalized_unit": "V",
}
RANGE: dict[str, object] = {
    QUALIFIER: "recommended_operating",
    "parameter.min": "1.70",
    "parameter.typ": "3.3",
    "parameter.max": "5.5",
    "parameter.normalized_unit": "V",
    "parameter.native_code": "P-17",
    "parameter.value_text": "1.7 to 5.5",
}
LOST = "parameter.conversion_rule"
SERIES = {"temperature_k": 298, "rail": "io"}


def _observed(
    details: dict[str, object],
    raw: str | None = "5",
    conditions: dict[str, object] | None = None,
    **changes: object,
) -> ObservationSnapshot:
    """A parameter of the company in the snapshot, with the claims of one source."""
    company = _offer_snapshot().objects[0]
    values = {FIELD: "electrical.vcc", UNIT: "V", RAW: raw, **details}
    readings = tuple(
        replace(
            Reading(name, "added", value, True, conditions=conditions, rights="permitted"),
            **changes,  # type: ignore[arg-type]
        )
        for name, value in values.items()
        if value is not None
    )
    return ObservationSnapshot(
        "core.parameter_observation", company.kn_id, company.class_id, readings
    )


def _known(*observations: ObservationSnapshot) -> Snapshot:
    base = _offer_snapshot()
    return replace(base, objects=base.objects[:1], observations=observations)


def _held(owner: Owner) -> dict[str, object]:
    """What the metadata of the one parameter holds for KN."""
    (row,) = owner.site.created(PARAMETERS)
    found: dict[str, object] = owner.site.metadata["parameter", row["pk"]]["fields"]
    return found


def _changes(plan: ExportPlan) -> list[tuple[str, str, object, object]]:
    return [
        (item.action, field.field_id, field.before, field.after)
        for item in plan.objects
        for field in item.fields
    ]


def _reads(owner: Owner) -> int:
    return sum(
        (method, path.startswith("/api/metadata/parameter/")) == ("GET", True)
        for method, path in owner.site.requests
    )


@pytest.mark.parametrize("details", [LIMIT, RANGE], ids=["limit", "range"])
@pytest.mark.parametrize("conditions", [None, SERIES], ids=["named", "digest"])
def test_details_reach_the_metadata_and_a_second_plan_writes_nothing(
    owner: Owner, details: dict[str, object], conditions: dict[str, object] | None
) -> None:
    snapshot = _known(_observed({**details, LOST: "exact"}, conditions=conditions))
    plan = owner.plan(snapshot)
    assert not plan.blocked
    assert _written(owner.apply(plan)) >= {RAW, *details}
    assert _held(owner) == details
    assert owner.row(PARAMETERS)["data"] == "5"
    owner.site.requests.clear()
    again = owner.plan(snapshot)
    assert (again.objects, again.conflicts, again.blocked) == ((), (), ())
    assert _reads(owner) == 0, "an unchanged KN value costs no request"


def test_every_field_is_sent_as_the_loss_report_says(owner: Owner) -> None:
    contract = load(ROOT)
    report = {
        item.field_id: item
        for item in loss_report(_adapter(), contract)
        if item.field_id.startswith("parameter.")
    }
    details = {name for name, item in report.items() if item.classification == METADATA}
    assert details == {*LIMIT, *RANGE} and all(report[name].written for name in details)
    plan = owner.plan(_known(_observed({**LIMIT, **RANGE, LOST: "exact"})))
    sent = {name for _, name, _, _ in _changes(plan)}
    assert details <= sent and LOST not in sent
    assert report[LOST].classification == NOT_REPRESENTABLE and report[LOST].reason
    assert {"field_id": LOST, "reason": report[LOST].reason} in plan.losses
    assert counts(loss_report(_adapter(), contract)) == {
        "native": 26,
        "parameter": 38,
        "metadata": 19,
        "not_representable": 38,
    }


@pytest.mark.parametrize("conditions", [None, SERIES], ids=["named", "digest"])
def test_a_changed_detail_is_updated_alone(
    owner: Owner, conditions: dict[str, object] | None
) -> None:
    owner.apply(owner.plan(_known(_observed(LIMIT, conditions=conditions))))
    owner.site.requests.clear()
    wanted = _known(_observed({**LIMIT, CONDITIONS: {}}, conditions=conditions))
    plan = owner.plan(wanted)
    assert _reads(owner) == 1
    assert _changes(plan) == [("update", CONDITIONS, LIMIT[CONDITIONS], {})]
    assert _written(owner.apply(plan)) == {CONDITIONS}
    assert _held(owner) == {**LIMIT, CONDITIONS: {}}, "an empty set says that no condition holds"
    assert owner.plan(wanted).objects == ()


def test_an_owner_edit_of_a_detail_stays_and_is_a_conflict(owner: Owner) -> None:
    owner.apply(owner.plan(_known(_observed(LIMIT))))
    wanted = _known(_observed({**LIMIT, QUALIFIER: "declared", "parameter.max": "6"}))
    plan = owner.plan(wanted)
    _held(owner)[QUALIFIER] = "measured"
    result = owner.apply(plan)
    assert [name for _, name in _fields(result)] == [QUALIFIER]
    assert _held(owner)[QUALIFIER] == "measured" and _held(owner)["parameter.max"] == "6"
    after = owner.plan(wanted)
    assert (after.objects, _conflicts(after)) == ((), [(QUALIFIER, "declared", "measured")])
    assert owner.apply(after).claims == 1
    assert [item.field_id for item in owner.opened] == [QUALIFIER]


def test_an_apply_that_stops_between_details_resumes(owner: Owner) -> None:
    plan = owner.plan(_known(_observed(LIMIT)))
    path = "/api/metadata/parameter/"
    real, seen = owner.site._answer, 0

    def stop(method: str, asked: str, request: object) -> object:
        nonlocal seen
        if method == "PATCH" and asked.startswith(path):
            seen += 1
            if seen == 3:
                owner.site.fail("GET", path, 401)
        return real(method, asked, request)  # type: ignore[arg-type]

    owner.site._answer = stop  # type: ignore[assignment,method-assign]
    with pytest.raises(ExportError):
        owner.apply(plan)
    assert set(_held(owner)) < set(LIMIT)
    owner.apply(plan)
    assert _held(owner) == LIMIT
    assert seen == 1 + len(LIMIT), "the binding, and each detail once"
    assert len(owner.site.created(PARAMETERS)) == 1


def test_numbers_in_a_condition_set_compare_by_value(owner: Owner) -> None:
    """A JSON store can write one number in another way. A flag is no number."""
    first = {"temperature_k": 298, "load": 1e22, "on": True, "steps": [1, 2.5]}
    owner.apply(owner.plan(_known(_observed({CONDITIONS: first}))))
    held = _held(owner)
    held[CONDITIONS] = {
        "temperature_k": 298.0,
        "load": 10**22,
        "on": True,
        "steps": [1, 2.5],
    }
    second = {**first, "temperature_k": 300}
    ((action, name, _, after),) = _changes(owner.plan(_known(_observed({CONDITIONS: second}))))
    assert (action, name, after) == ("update", CONDITIONS, second)
    held[CONDITIONS] = {**first, "on": 1}
    assert len(owner.plan(_known(_observed({CONDITIONS: second}))).conflicts) == 1


def test_what_others_keep_in_the_metadata_stays_as_it_is(owner: Owner) -> None:
    owner.apply(owner.plan(_known(_observed(LIMIT))))
    held = owner.site.metadata["parameter", owner.row(PARAMETERS)["pk"]]
    held["plugin"] = {"ratio": 1.5}
    held["fields"]["note"] = {"weight": 2.25}
    owner.apply(owner.plan(_known(_observed({**LIMIT, QUALIFIER: "declared"}))))
    assert held is not owner.site.metadata["parameter", owner.row(PARAMETERS)["pk"]]
    held = owner.site.metadata["parameter", owner.row(PARAMETERS)["pk"]]
    assert held["plugin"] == {"ratio": 1.5} and held["fields"]["note"] == {"weight": 2.25}
    assert held["fields"][QUALIFIER] == "declared"


def test_metadata_without_a_field_object_does_not_stop_a_plan(owner: Owner) -> None:
    owner.apply(owner.plan(_known(_observed(LIMIT))))
    key = owner.row(PARAMETERS)["pk"]
    owner.site.metadata["parameter", key]["fields"] = "a note of the owner"
    plan = owner.plan(_known(_observed({**LIMIT, QUALIFIER: "declared"})))
    assert plan.objects == ()
    assert _conflicts(plan) == [(QUALIFIER, "declared", None)]


def test_a_detail_that_the_audience_may_not_receive_is_counted_and_not_named() -> None:
    observed = _observed(LIMIT)
    hidden = tuple(
        replace(item, rights="restricted", value="derived") if item.field_id == QUALIFIER else item
        for item in observed.readings
    )
    shared = Audience(name="shared", rights=frozenset({"permitted"}))
    plan = _plan(_known(replace(observed, readings=hidden)), audience=shared)
    assert plan.excluded_rights == 1
    assert QUALIFIER not in {name for _, name, _, _ in _changes(plan)}
    assert "derived" not in json.dumps(plan.document())


def test_the_rights_of_a_detail_do_not_restrict_the_shared_template() -> None:
    observed = _observed(LIMIT)
    private = tuple(
        replace(item, rights="owner_private") if item.field_id == QUALIFIER else item
        for item in observed.readings
    )
    plan = _plan(_known(replace(observed, readings=private)))
    rights = {item.resource: item.rights for item in plan.objects}
    assert rights["parameter_template"] == rights["parameter"] == "permitted"


def test_a_list_in_place_of_a_condition_set_is_an_owner_edit(owner: Owner) -> None:
    owner.apply(owner.plan(_known(_observed(LIMIT))))
    held = owner.site.metadata["parameter", owner.row(PARAMETERS)["pk"]]["fields"]
    held["parameter.conditions"] = [held["parameter.conditions"]]
    plan = owner.plan(_known(_observed({**LIMIT, QUALIFIER: "declared"})))
    assert [name for name, _, _ in _conflicts(plan)] == ["parameter.conditions"]


def test_only_the_value_is_checked_against_the_unit_of_the_template() -> None:
    plan = _plan(_known(_observed({**LIMIT, "parameter.value_text": "at most 5 V"})))
    assert plan.blocked == ()
    refused = _plan(_known(_observed(LIMIT, raw="about five")))
    assert [item.reason for item in refused.blocked] == [
        "parameter.raw_value incompatible with parameter.unit"
    ]


def _price(price: str, **changes: object) -> Snapshot:
    conditions = {"price.currency": "USD", "price.customer_class": "account", "price.quantity": 1}
    values = {"price.quantity": 1, "price.unit_price": price, "price.currency": "USD"}
    return _offer_snapshot(
        tuple(
            Reading(name, "added", value, True, conditions=conditions, **changes)  # type: ignore[arg-type]
            for name, value in values.items()
        )
    )


@pytest.mark.parametrize(
    "snapshot",
    [
        lambda source: _known(
            _observed({}, "6", {"parameter": "Vcc"}, rights="owner_private", source_id=source)
        ),
        lambda source: _known(_observed(LIMIT, None, {"parameter": "Vcc"}, source_id=source)),
        lambda source: _price("0.42", rights="owner_private", source_id=source),
    ],
    ids=["value", "details", "price"],
)
def test_what_this_instance_stated_is_not_created_again(
    snapshot: Callable[[str], Snapshot],
) -> None:
    """An import read the observation from this InvenTree, which therefore has it already."""
    profile = ExportProfile(profile_id="supply", create_parts=True)
    observations = {"parameter", "parameter_template", "supplier_price_break"}

    def planned(source: str) -> set[str]:
        plan = _plan(snapshot(source), profile)
        found = {item.resource for item in (*plan.objects, *plan.blocked)}
        return found & observations

    assert planned(SOURCE) == set()
    assert planned("microelectronics:other") != set()
