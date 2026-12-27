"""Unit-bearing parameters must be usable by InvenTree before apply starts."""

from dataclasses import replace
from pathlib import Path

import pytest

from kn.interchange.inventree.export.shapes import Remote
from tests.interchange.inventree.test_plan_objects import (
    FIELD,
    PROFILE,
    RAW,
    _parameter,
    _parameters,
    _reading,
)
from tests.interchange.inventree.test_write_export import Memory, _apply, _binding, _plan

UNIT = "parameter.unit"
VOLTAGE = "rating.voltage"


@pytest.mark.parametrize("raw", ["C", "NaN", "3.3 A"])
def test_a_bad_quantity_does_not_stop_other_parameters(tmp_path: Path, raw: str) -> None:
    base = _parameters()
    company, part, offer = base.objects
    bad = _parameter(offer, _reading(FIELD, VOLTAGE), _reading(RAW, raw), _reading(UNIT, "V"))
    snapshot = replace(base, observations=(*base.observations[:2], bad))
    plan = _plan(snapshot, PROFILE)
    writer = Memory()
    first = _apply(tmp_path, plan, writer)
    assert [(b.kn_id, b.reason) for b in plan.blocked] == [
        (offer.kn_id, "parameter.raw_value incompatible with parameter.unit")
    ]
    assert not any(o.resource == "supplier_part" or o.series == VOLTAGE for o in plan.objects)
    assert {o.kn_id for o in plan.objects if o.resource == "parameter"} == {
        company.kn_id,
        part.kn_id,
    }
    assert {r.outcome for r in first.receipts} == {"read_back_equal"}
    sent = (writer.created.copy(), writer.writes.copy())
    assert _apply(tmp_path, plan, writer).receipts == ()
    assert (writer.created, writer.writes) == sent


@pytest.mark.parametrize("raw", ["0", "-3.3", "3.3 V", "3300mV", "1e-3"])
def test_a_valid_quantity_keeps_its_original_text(raw: str) -> None:
    base = _parameters()
    observation = _parameter(base.objects[0], _reading(RAW, raw), _reading(UNIT, "V"))
    plan = _plan(replace(base, observations=(observation,)), PROFILE)
    assert not plan.blocked
    assert [o.wire["data"] for o in plan.objects if o.resource == "parameter"] == [raw]


@pytest.mark.parametrize("bound", [False, True])
def test_the_template_unit_also_applies_to_a_value_without_its_own_unit(bound: bool) -> None:
    base = _parameters()
    company, part, _ = base.objects
    bad = _parameter(company, _reading(FIELD, VOLTAGE), _reading(RAW, "C"))
    good = _parameter(part, _reading(FIELD, VOLTAGE), _reading(RAW, "5"), _reading(UNIT, "V"))
    template = _binding("parameter_template", bad.class_id, "", "9")
    plan = _plan(
        replace(base, observations=(bad,) if bound else (bad, good)),
        PROFILE,
        bindings=(replace(template, series=VOLTAGE, kn_id=None),) if bound else (),
        remotes=(Remote("parameter_template", "9", {UNIT: "V"}),) if bound else (),
    )
    assert [item.kn_id for item in plan.blocked] == [company.kn_id]
    assert [item.kn_id for item in plan.objects if item.resource == "parameter"] == (
        [] if bound else [part.kn_id]
    )


def test_different_units_for_one_template_do_not_depend_on_subject_order() -> None:
    base = _parameters()
    observations = tuple(
        _parameter(owner, _reading(FIELD, VOLTAGE), _reading(RAW, "3"), _reading(UNIT, symbol))
        for owner, symbol in zip(base.objects[:2], ("V", "mV"), strict=True)
    )
    for order in (observations, observations[::-1]):
        plan = _plan(replace(base, observations=order), PROFILE)
        assert [item.reason for item in plan.blocked] == ["conflicting parameter.unit"] * 2
        assert not any(item.resource.startswith("parameter") for item in plan.objects)
