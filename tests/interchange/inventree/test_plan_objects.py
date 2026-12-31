"""Applies with typed parameter owners and objects that cannot be created."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from kn.evidence.ranking import Audience
from kn.evidence.reviews import ReviewItem
from kn.interchange.export.model import ObjectSnapshot, ObservationSnapshot, Reading, Snapshot
from kn.interchange.inventree.export.model import Blocked
from kn.interchange.inventree.export.profile import ExportProfile
from kn.interchange.inventree.export.shapes import Remote
from kn.interchange.inventree.export.store import load_plan, save_plan
from kn.interchange.load import load
from tests.interchange.builders import identity
from tests.interchange.inventree.test_write_export import (
    NAME,
    ROOT,
    Memory,
    _adapter,
    _apply,
    _binding,
    _edited_company,
    _offer_snapshot,
    _plan,
    _session,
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


def test_an_ownerless_document_does_not_stop_other_writes_or_reviews(tmp_path: Path) -> None:
    document = ObjectSnapshot(
        kn("d1"),
        "core.document_reference",
        "active",
        attributes=identity(load(ROOT), "core.document_reference", "permitted"),
        readings=(_reading("document.uri", "https://example.org/doc"),),
    )
    base = _offer_snapshot()
    company = replace(base.objects[0], kn_id=kn("b4"))
    plan = _plan(replace(base, objects=(document, company)))
    plan = replace(plan, conflicts=_edited_company().conflicts)
    writer = Memory()
    reviews: list[ReviewItem] = []
    result = _apply(tmp_path, plan, writer, reviews.extend)
    assert plan.blocked == (Blocked("attachment", document.kn_id, "", "missing owner"),)
    assert [resource for resource, _ in writer.created] == ["company"]
    assert [row.outcome for row in result.receipts] == ["read_back_equal"]
    assert [item.kind for item in reviews] == ["owner_override"]
    assert _apply(tmp_path, plan, writer).receipts == ()
    assert len(writer.created) == len(writer.writes) == 1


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


def test_a_bound_company_still_updates_its_website() -> None:
    base = _offer_snapshot()
    company = replace(base.objects[0], readings=(_reading(WEBSITE, "https://example.org"),))
    plan = _plan(
        replace(base, objects=(company,)),
        bindings=(_binding("company", company.class_id, company.kn_id, "7"),),
        remotes=(Remote("company", "7", {NAME: "Existing"}),),
    )
    assert plan.blocked == ()
    (update,) = plan.objects
    assert (update.action, update.counterpart_key) == ("update", "7")
    assert [item.field_id for item in update.fields] == [WEBSITE]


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


def test_a_shared_series_uses_the_subject_of_each_observation(tmp_path: Path) -> None:
    base = _offer_snapshot()
    reading = replace(_reading(RAW, "10"), conditions={"series": "rating.shared"})
    observations = tuple(_parameter(item, reading) for item in base.objects)
    plan = _plan(replace(base, observations=observations), PROFILE)
    writer = Memory()
    result = _apply(tmp_path, plan, writer)
    assert [row.outcome for row in result.receipts if row.field_id == RAW] == [
        "read_back_equal"
    ] * 3
    assert [body["model_type"] for kind, body in writer.created if kind == "parameter"] == list(
        MODELS
    )


def test_a_parameter_uses_an_existing_owner_without_planning_an_update(tmp_path: Path) -> None:
    snapshot = _parameters()
    owner = snapshot.objects[0]
    binding = _binding("company", owner.class_id, owner.kn_id, "42")

    _session(tmp_path).bind(binding)
    plan = _plan(
        replace(
            snapshot,
            objects=(replace(owner, readings=()),),
            observations=snapshot.observations[:1],
        ),
        bindings=(binding,),
        remotes=(Remote("company", "42", {}),),
    )
    writer = Memory()
    _apply(tmp_path, plan, writer)
    assert [body["model_id"] for kind, body in writer.created if kind == "parameter"] == [42]


def test_a_missing_company_cannot_own_a_parameter_through_its_old_binding() -> None:
    base = _parameters()
    owner = replace(base.objects[0], readings=(_reading(WEBSITE, "https://example.org"),))
    plan = _plan(
        replace(base, objects=(owner,), observations=base.observations[:1]),
        bindings=(_binding("company", owner.class_id, owner.kn_id, "42"),),
    )
    assert plan.objects == ()
    assert {item.resource for item in plan.blocked} == {"company", "parameter"}


def test_an_existing_parameter_needs_no_new_template_or_owner_to_change_data() -> None:
    base = _parameters()
    observation = base.observations[0]
    binding = _binding("parameter", observation.class_id, observation.subject_kn_id, "11")
    plan = _plan(
        replace(
            base,
            objects=(replace(base.objects[0], readings=()),),
            observations=(observation,),
        ),
        bindings=(replace(binding, series="rating.a"),),
        remotes=(Remote("parameter", "11", {RAW: "before"}),),
        last_writes={("parameter", "11", RAW): "before"},
    )
    assert not plan.blocked
    assert [(item.resource, item.action) for item in plan.objects] == [("parameter", "update")]


def test_an_unqualified_field_id_remains_the_template_name(tmp_path: Path) -> None:
    base = _offer_snapshot()
    owner = base.objects[0]
    observation = _parameter(owner, _reading(FIELD, "voltage"), _reading(RAW, "3.3"))
    plan = _plan(replace(base, objects=(owner,), observations=(observation,)))
    writer = Memory()
    _apply(tmp_path, plan, writer)
    assert [body["name"] for kind, body in writer.created if kind == "parameter_template"] == [
        "voltage"
    ]
