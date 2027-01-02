"""Applies with typed parameter owners and objects that cannot be created."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from kn.evidence.ranking import Audience
from kn.interchange.export.model import ObjectSnapshot, ObservationSnapshot, Reading, Snapshot
from kn.interchange.inventree.export.model import Blocked
from kn.interchange.inventree.export.profile import ExportProfile
from kn.interchange.inventree.export.store import load_plan, save_plan
from kn.interchange.load import load
from tests.interchange.builders import identity
from tests.interchange.inventree.test_write_export import (
    NAME,
    ROOT,
    Memory,
    _adapter,
    _apply,
    _offer_snapshot,
    _plan,
)
from tests.interchange.inventree.test_write_failures import _apply as apply_http
from tests.interchange.inventree.write_site import WriteSite
from tests.interchange.ledger_fixture import kn

PROFILE = ExportProfile(profile_id="supply", create_parts=True)
SHARED = Audience(name="shared", rights=frozenset({"permitted"}))
RAW = "parameter.raw_value"
FIELD = "parameter.field_id"
WEBSITE = "organization.website"
MODELS = ("company.company", "company.manufacturerpart", "company.supplierpart")


def _reading(field: str, value: str) -> Reading:
    return Reading(field, "added", value, True, rights="permitted")


def _parameter(owner: ObjectSnapshot, *readings: Reading) -> ObservationSnapshot:
    return ObservationSnapshot("core.parameter_observation", owner.kn_id, owner.class_id, readings)


def _parameters() -> Snapshot:
    snapshot = _offer_snapshot()
    company, part, offer = snapshot.objects
    return replace(
        snapshot,
        observations=(
            _parameter(company, replace(_reading(RAW, "A"), conditions={"series": "rating.a"})),
            _parameter(part, replace(_reading(RAW, "B"), conditions={"temperature_k": 298})),
            _parameter(
                offer,
                _reading(RAW, "3.3"),
                _reading("parameter.native_name", "Rating"),
                _reading("parameter.unit", "V"),
            ),
        ),
    )


@pytest.mark.parametrize(
    ("field_id", "value", "text"),
    [
        ("offer.minimum_order_quantity", 5, "5"),
        ("offer.authorized", True, "true"),
        ("offer.authorized", False, "false"),
    ],
)
def test_a_number_or_flag_is_the_text_of_its_parameter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, field_id: str, value: object, text: str
) -> None:
    site = WriteSite(_adapter())
    site.install(monkeypatch)
    base = _offer_snapshot()
    company, part, offer = base.objects
    offer = replace(offer, readings=(_reading(field_id, value),))
    plan = _plan(replace(base, objects=(company, part, offer)), PROFILE)
    save_plan(tmp_path, plan)
    result = apply_http(tmp_path, load_plan(tmp_path, plan.plan_id))
    assert [row["data"] for row in site.created("/api/parameter/")] == [text]
    assert {row.outcome for row in result.receipts} == {"read_back_equal"}


def test_each_parameter_reads_back_on_its_own_object(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    site = WriteSite(_adapter())
    site.install(monkeypatch)
    snapshot = _parameters()
    plan = _plan(snapshot, PROFILE)
    reverse = replace(snapshot, observations=snapshot.observations[::-1])
    assert plan == _plan(reverse, PROFILE)
    save_plan(tmp_path, plan)
    result = apply_http(tmp_path, load_plan(tmp_path, plan.plan_id))
    assert not plan.blocked
    assert {row.outcome for row in result.receipts} == {"read_back_equal"}
    assert sum(row.field_id == RAW for row in result.receipts) == 3
    endpoints = ("/api/company/", "/api/company/part/manufacturer/", "/api/company/part/")
    owners = [site.created(path)[0]["pk"] for path in endpoints]
    templates = {row["pk"]: row for row in site.created("/api/parameter/template/")}
    parameters = site.created("/api/parameter/")
    assert len(parameters) == len(templates) == 3
    assert {(r["model_type"], r["model_id"], r["data"]) for r in parameters} == set(
        zip(MODELS, owners, ("A", "B", "3.3"), strict=True)
    )
    for row in parameters:
        template = templates[row["template"]]
        assert template["model_type"] == row["model_type"]
        if row["data"] == "3.3":
            assert (template["name"], template["units"]) == ("Rating", "V")
    site.requests.clear()
    assert apply_http(tmp_path, plan).receipts == ()
    assert site.requests == []


@pytest.mark.parametrize("name", [None, "", "   ", "Private name"])
def test_a_company_needs_a_permitted_name_only_on_create(tmp_path: Path, name: str | None) -> None:
    base = _offer_snapshot()
    company = base.objects[0]
    readings = [_reading(WEBSITE, "https://example.org")]
    if name is not None:
        rights = "restricted" if name == "Private name" else "permitted"
        readings.append(replace(_reading(NAME, name), rights=rights))
    other = replace(company, kn_id=kn("b4"))
    partial = replace(company, readings=tuple(readings))
    snapshot = replace(base, objects=(partial, other))
    plan = _plan(snapshot, audience=SHARED)
    writer = Memory()
    _apply(tmp_path, plan, writer)
    assert [body.get("name") for _, body in writer.created] == ["Seller"]
    assert plan.blocked == (Blocked("company", company.kn_id, "", "missing organization.name"),)
    assert "Private name" not in json.dumps(plan.document())
    assert plan.excluded_rights == int(name == "Private name")
    assert _apply(tmp_path, plan, writer).receipts == ()
    assert len(writer.created) == len(writer.writes) == 1


def test_a_blocked_company_leaves_no_unbound_children(tmp_path: Path) -> None:
    base = _parameters()
    company, part, offer = base.objects
    partial = replace(company, readings=(_reading(WEBSITE, "https://example.org"),))
    snapshot = replace(base, objects=(partial, part, offer))
    plan = _plan(snapshot, PROFILE)
    writer = Memory()
    _apply(tmp_path, plan, writer)
    assert not writer.created
    assert {item.kn_id for item in plan.blocked if item.resource == "parameter"} == {
        company.kn_id,
        part.kn_id,
        offer.kn_id,
    }
    assert all(item.reason for item in plan.blocked)


@pytest.mark.parametrize("description", [FIELD, "parameter.native_name"])
def test_a_parameter_without_data_or_a_supported_owner_is_blocked(
    tmp_path: Path, description: str
) -> None:
    base = _offer_snapshot()
    company = base.objects[0]
    family = "core.product_family"
    unknown = ObjectSnapshot(
        kn("d1"), family, "active", attributes=identity(load(ROOT), family, "permitted")
    )
    observations = (
        _parameter(company, _reading(description, "rating.d")),
        _parameter(unknown, replace(_reading(RAW, "E"), conditions={"series": "rating.e"})),
    )
    plan = _plan(replace(base, objects=(company, unknown), observations=observations))
    writer = Memory()
    _apply(tmp_path, plan, writer)
    assert [resource for resource, _ in writer.created] == ["company"]
    assert {(row.kn_id, row.reason) for row in plan.blocked} == {
        (company.kn_id, "missing parameter.raw_value"),
        (unknown.kn_id, "missing owner"),
    }
