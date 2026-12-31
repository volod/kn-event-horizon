"""A plan compares references and metadata with what InvenTree holds, and apply checks both."""

from dataclasses import replace
from pathlib import Path

import pytest

from kn.evidence.ranking import Audience
from kn.i18n import Translator
from kn.i18n.inventree_output import inventree_result
from kn.interchange.export.model import Snapshot
from kn.interchange.inventree.export import prepare
from kn.interchange.inventree.export.current import Known
from kn.interchange.inventree.export.errors import ExportError
from kn.interchange.inventree.export.http import HttpWriter
from kn.interchange.inventree.export.model import ExportPlan
from kn.interchange.inventree.export.pacing import Pacing
from kn.interchange.inventree.snapshots import sealed
from kn.interchange.sync.fold import fold
from kn.interchange.sync.journal import Journal
from kn.interchange.sync.sent import sent_values
from tests.interchange.inventree.snapshot_edits import ROOT, edited
from tests.interchange.inventree.test_parameter_details import (
    LIMIT,
    PARAMETERS,
    _known,
    _observed,
)
from tests.interchange.inventree.test_stale_edits import (
    COMPANIES,
    Owner,
    _company,
    _conflicts,
    _described,
    _fields,
    _kn,
    _written,
    owner,
)
from tests.interchange.inventree.write_site import instance
from tests.interchange.ledger_fixture import kn

__all__ = ["owner"]
TEMPLATES = "/api/parameter/template/"
PARTS, OFFERS = "/api/company/part/manufacturer/", "/api/company/part/"
MAKER, LONG = "part.manufacturer", "part.description_long"


def _metadata_reads(owner: Owner) -> int:
    return sum(path.startswith("/api/metadata/") for _, path in owner.site.requests)


def _with_other_maker(snapshot: Snapshot) -> Snapshot:
    company, part, offer = snapshot.objects
    readings = tuple(
        replace(item, value=kn("b4")) if item.field_id == MAKER else item for item in part.readings
    )
    other = _company("b4", name="Other Maker")
    return replace(snapshot, objects=(company, other, replace(part, readings=readings), offer))


def _changes(plan: ExportPlan) -> list[tuple[str, object, object]]:
    return [(item.field_id, item.before, item.after) for row in plan.objects for item in row.fields]


def test_what_kn_wrote_to_references_and_metadata_is_no_conflict(owner: Owner) -> None:
    owner.apply(owner.plan(_described("first")))
    owner.site.requests.clear()
    plan = owner.plan(_described("first"))
    assert (plan.objects, plan.conflicts) == ((), ())
    assert _metadata_reads(owner) == 0, "an unchanged KN value costs no request"


def test_a_changed_reference_and_metadata_field_are_updated(owner: Owner) -> None:
    owner.apply(owner.plan(_described("first")))
    owner.site.requests.clear()
    plan = owner.plan(_with_other_maker(_described("second")))
    assert _metadata_reads(owner) == 1
    assert (LONG, "first", "second") in _changes(plan)
    assert (MAKER, kn("b1"), kn("b4")) in _changes(plan)
    result = owner.apply(plan)
    assert result.changed == () and _written(result) >= {LONG, MAKER}
    other = next(row for row in owner.site.created(COMPANIES) if row["name"] == "Other Maker")
    assert owner.row(PARTS)["manufacturer"] == other["pk"]
    after = owner.plan(_with_other_maker(_described("second")))
    assert (after.objects, after.conflicts) == ((), ())


def test_edits_of_a_reference_and_of_metadata_after_the_plan_stay(owner: Owner) -> None:
    owner.apply(owner.plan(_described("first")))
    wanted = _with_other_maker(_described("second"))
    plan = owner.plan(wanted)
    owner.site.objects[COMPANIES][77] = {"pk": 77, "name": "Not In KN"}
    part = owner.row(PARTS)
    part["manufacturer"] = 77
    owner.site.metadata["manufacturerpart", part["pk"]]["fields"][LONG] = "owner text"
    result = owner.apply(plan)
    assert {field for _, field in _fields(result)} == {LONG, MAKER}
    assert part["manufacturer"] == 77
    unknown = {"key": "77", "resource": "company"}
    after = owner.plan(wanted)
    assert sorted(_conflicts(after)) == [
        (LONG, "second", "owner text"),
        (MAKER, kn("b4"), unknown),
    ]
    assert owner.apply(after).claims == 2
    assert len(owner.opened) == 2


def test_a_reference_to_a_company_with_the_same_name_is_no_conflict(owner: Owner) -> None:
    """The owner entered the company. No change of its own binds it, so only its name tells."""
    snapshot = _described("first")
    owner.apply(owner.plan(snapshot))
    owner.site.objects[COMPANIES][77] = {"pk": 77, "name": "Other Maker"}
    owner.row(PARTS)["manufacturer"] = 77
    plan = owner.plan(_with_other_maker(snapshot))
    assert (plan.objects, plan.conflicts) == ((), ())


def test_the_command_names_each_field_that_it_kept(owner: Owner) -> None:
    kept = {"counterpart_key": "9", "field_id": "organization.name", "resource": "company"}
    result: dict[str, object] = {
        "changed": [{**kept, "kn_id": kn("b1"), "series": ""}],
        "claims": 0,
        "gone": [],
        "left": [{"kn_id": kn("b2"), "resource": "manufacturer_part", "series": ""}],
        "plan_id": "p",
        "receipts": 2,
        "skipped": 1,
        "status": "applied",
    }
    lines = inventree_result(Translator("en"), result).splitlines()
    assert lines[1:] == [
        "kept, changed since the plan: company 9 organization.name",
        f"not created, its company lost a role since the plan: manufacturer_part {kn('b2')}",
    ]


@pytest.mark.parametrize("name", ["A2"])
def test_a_plan_after_a_trimmed_name_still_updates_it(owner: Owner, name: str) -> None:
    owner.apply(owner.plan(_kn(_company(name="  A  "))))
    assert owner.row()["name"] == "A"
    plan = owner.plan(_kn(_company(name=name)))
    assert _changes(plan) == [("organization.name", "A", name)]
    assert _written(owner.apply(plan)) == {"organization.name"}


class Commands:
    """`plan_export` and `apply_export` over the scripted instance, without a database."""

    def __init__(self, owner: Owner) -> None:
        self.owner = owner
        self.held: list[Snapshot] = []
        self.checked: list[ExportPlan] = []

    def known(
        self, _engine: object, data_dir: Path, instance_id: str, _audience: str, _source: str
    ) -> Known:
        events = Journal(data_dir, instance_id).read()
        return Known(self.held[-1], (), fold(events), frozenset(), sent_values(events), {})

    def planned(self, snapshot: Snapshot) -> dict[str, object]:
        self.held.append(snapshot)
        return prepare.plan_export(
            ROOT, self.owner.data, "vl-itree", "vl-itree", Audience(name="internal")
        )

    def applied(self, plan: dict[str, object]) -> dict[str, object]:
        return prepare.apply_export(ROOT, self.owner.data, str(plan["plan_id"]))


@pytest.fixture
def commands(owner: Owner, monkeypatch: pytest.MonkeyPatch) -> Commands:
    live = sealed(edited([]))
    found = Commands(owner)

    class Probed:
        def snapshot(self) -> object:
            return live

    class Unchanged:
        def __init__(self, *_args: object) -> None: ...

        def settle(self, _engine: object) -> None: ...

        def __call__(self) -> None: ...

    monkeypatch.setattr(prepare, "resolve_instance", lambda *_args: instance(owner.data))
    monkeypatch.setattr(prepare, "probe", lambda *_args, **_options: Probed())
    monkeypatch.setattr(prepare, "pacing", lambda _config: Pacing(500, 1000, 1.0))
    monkeypatch.setattr(prepare, "engine_from_env", lambda role="reader": None)
    monkeypatch.setattr(prepare, "read_known", found.known)
    monkeypatch.setattr(prepare, "CurrentPlan", Unchanged)
    monkeypatch.setattr(
        prepare, "require_evidence", lambda _engine, plan: found.checked.append(plan)
    )
    monkeypatch.setattr(prepare, "_record", owner.opened.extend)
    return found


def test_a_plan_from_the_entry_point_knows_the_template_that_a_stopped_apply_left(
    commands: Commands, owner: Owner
) -> None:
    """Without the create log the template would look like one of the owner."""
    snapshot = _known(_observed(LIMIT))
    owner.site.fail("POST", TEMPLATES, 502, after=True)
    with pytest.raises(ExportError):
        commands.applied(commands.planned(snapshot))
    assert len(owner.site.created(TEMPLATES)) == 1
    plan = commands.planned(snapshot)
    assert plan["blocked"] == 0
    assert commands.applied(plan)["status"] == "applied"
    assert len(owner.site.created(TEMPLATES)) == len(owner.site.created(PARAMETERS)) == 1
    again = commands.planned(snapshot)
    assert (again["objects"], again["conflicts"], again["blocked"]) == (0, 0, 0)


def test_plan_and_apply_from_the_entry_point_keep_and_report_an_edit(
    commands: Commands, owner: Owner
) -> None:
    planned, applied, checked = commands.planned, commands.applied, commands.checked
    first = planned(_described("first"))
    assert applied(first)["changed"] == []
    # Once before the first request, and once before each object.
    assert {item.plan_id for item in checked} == {first["plan_id"]}
    assert len(checked) == 1 + int(str(first["objects"]))
    plan = planned(_described("second"))
    assert (plan["objects"], plan["conflicts"]) == (1, 0)
    key = owner.row(PARTS)["pk"]
    owner.site.metadata["manufacturerpart", key]["fields"][LONG] = "owner text"
    result = applied(plan)
    assert (result["status"], result["receipts"]) == ("applied", 0)
    assert result["changed"] == [
        {
            "counterpart_key": str(key),
            "field_id": LONG,
            "kn_id": kn("b2"),
            "resource": "manufacturer_part",
            "series": "",
        }
    ]
    again = planned(_described("second"))
    assert (again["objects"], again["conflicts"]) == (0, 1)
    assert applied(again)["claims"] == 1 and len(owner.opened) == 1


def test_a_reference_to_an_object_that_is_not_bound_stops_only_itself(owner: Owner) -> None:
    owner.apply(owner.plan(_described("first")))
    wanted = _with_other_maker(_described("second"))
    # The new manufacturer has no permitted value, so the plan does not create its company.
    known = tuple(item for item in wanted.objects if item.kn_id != kn("b4"))
    plan = owner.plan(replace(wanted, objects=known))
    assert [(item.resource, item.kn_id, item.reason) for item in plan.blocked] == [
        ("manufacturer_part", kn("b2"), "missing object of part.manufacturer")
    ]
    assert _changes(plan) == [(LONG, "first", "second")]
    assert _written(owner.apply(plan)) == {LONG}


def test_a_create_names_its_references_by_their_keys(
    owner: Owner, monkeypatch: pytest.MonkeyPatch
) -> None:
    bodies: dict[str, dict[str, object]] = {}
    create = HttpWriter.create

    def recorded(self: HttpWriter, resource: str, body: dict[str, object]) -> str:
        bodies[resource] = body
        return create(self, resource, body)

    monkeypatch.setattr(HttpWriter, "create", recorded)
    owner.apply(owner.plan(_described("first")))
    company, part = owner.row(COMPANIES)["pk"], owner.row(PARTS)["pk"]
    assert bodies["manufacturer_part"]["manufacturer"] == company
    offer = bodies["supplier_part"]
    assert (offer["supplier"], offer["manufacturer_part"]) == (company, part)
