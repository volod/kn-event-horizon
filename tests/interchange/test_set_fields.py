"""An object record holds one member of a set field, and each other member is reported."""

import io
import json
from dataclasses import replace
from typing import Any
from zipfile import ZipFile

import pytest

from kn.evidence.ranking import Audience
from kn.interchange.export.model import ObjectSnapshot, Reading, Snapshot
from kn.interchange.export.package import build_package
from kn.interchange.export.render import RIGHTS_REASON, VALUE_REASON
from kn.interchange.export.ties import CONDITION_SETS, SET_MEMBERS
from kn.interchange.inventree.export.left_out import NO_FLAG
from kn.interchange.load import load
from kn.quality.project_root import discover_project_root
from tests.interchange.builders import ORG, held, identity, provenance
from tests.interchange.inventree.test_write_export import _plan
from tests.interchange.sealing import read_records
from tests.organization_roles import BRAND_OWNER, DISTRIBUTOR, MANUFACTURER, ROLE

CONTRACT = load(discover_project_root())
ALIAS, TAX = "organization.alias", "organization.tax_id"
NAME = "organization.name"
PUBLIC, PRIVATE = "CC0-1.0", "owner_private"
SHARED = Audience(name="internal", rights=frozenset({PUBLIC}))
PLACE = "core.organization", ORG


def _member(field_id: str, value: str, rights: str = PUBLIC, **extra: Any) -> Reading:
    context = {"provenance": provenance(), "rights": rights, "source_id": "fixture:org"}
    return Reading(field_id, "added", value, True, member=True, **context, **extra)


def _snapshot(*readings: Reading) -> Snapshot:
    named = identity(CONTRACT, PLACE[0], name="Example")
    company = ObjectSnapshot(
        ORG, PLACE[0], "active", attributes=named, readings=readings, classes=(held(PLACE[0]),)
    )
    return Snapshot("2026-06-15T00:00:00Z", (company,))


def _package(*readings: Reading) -> tuple[list[str], dict[str, int], bytes]:
    """The values that the record holds, the count of each loss reason, and the package."""
    payload = build_package(_snapshot(*readings), CONTRACT, SHARED, producer_instance_id="fixture")
    (record,) = read_records(payload, CONTRACT)
    with ZipFile(io.BytesIO(payload)) as archive:
        losses = json.loads(archive.read("loss-report.json"))["items"]
    assert all((item["class"], item["kn_id"]) == PLACE for item in losses)
    values = [field["value"] for field in record["fields"]]
    return values, {item["reason"]: item["count"] for item in losses}, payload


@pytest.mark.parametrize(
    ("readings", "values", "losses"),
    [
        ([_member(ALIAS, name) for name in "ABC"], ["A"], {SET_MEMBERS: 2}),
        ([_member(ALIAS, "A"), _member(ALIAS, "A")], ["A"], {}),
        (
            [_member(TAX, "SECRET", PRIVATE), _member(TAX, "B"), _member(TAX, "C")],
            ["B"],
            {RIGHTS_REASON: 1, SET_MEMBERS: 1},
        ),
        (
            [_member(TAX, "SECRET", PRIVATE), _member(TAX, "SECRET2", PRIVATE)],
            [],
            {RIGHTS_REASON: 2},
        ),
        (
            [_member(ROLE, "unknown"), _member(ROLE, DISTRIBUTOR)],
            [DISTRIBUTOR],
            {VALUE_REASON: 1},
        ),
        (
            [
                _member(ALIAS, "A", conditions={"region": "fi"}),
                _member(ALIAS, "SECRET", PRIVATE, conditions={"region": "se"}),
                _member(ALIAS, "B"),
                _member(ALIAS, "C"),
            ],
            ["B"],
            {CONDITION_SETS: 1, RIGHTS_REASON: 1, SET_MEMBERS: 1},
        ),
    ],
    ids=["several", "one-value", "best-withheld", "all-withheld", "unusable", "condition-sets"],
)
def test_a_record_holds_one_member_and_counts_the_others(
    readings: list[Reading], values: list[str], losses: dict[str, int]
) -> None:
    held_values, counts, payload = _package(*readings)
    assert (held_values, counts) == (values, losses)
    assert b"SECRET" not in payload


def test_a_plan_names_the_members_without_a_place_and_counts_the_withheld_ones() -> None:
    name = replace(_member(NAME, "Example"), member=False)
    snapshot = _snapshot(
        name,
        _member(TAX, "SECRET", PRIVATE),
        _member(TAX, "B"),
        _member(TAX, "C"),
        _member(TAX, "D"),
        _member(TAX, "E", conditions={"region": "fi"}),
        _member(TAX, "SECRET", PRIVATE, conditions={"region": "se"}),
        _member(ROLE, MANUFACTURER),
        _member(ROLE, BRAND_OWNER),
        _member(ROLE, DISTRIBUTOR, PRIVATE),
        # InvenTree has no field for an alias, and the loss report of the plan says so.
        _member(ALIAS, "A"),
        _member(ALIAS, "E"),
    )
    plan = _plan(snapshot, audience=SHARED)
    (company,) = plan.objects
    sent = {item.field_id: item.after for item in company.fields}
    assert sent == {NAME: "Example", TAX: "B", ROLE: MANUFACTURER}
    found = [(item.kn_id, item.field_id, item.reason, item.count) for item in plan.undecided]
    assert found == [
        (ORG, ROLE, NO_FLAG, 1),
        (ORG, TAX, CONDITION_SETS, 1),
        (ORG, TAX, SET_MEMBERS, 2),
    ]
    assert plan.excluded_rights == 3
    assert "SECRET" not in json.dumps(plan.document())
    general = replace(snapshot.objects[0], readings=(name, _member(ROLE, DISTRIBUTOR, PRIVATE)))
    # Two flags share the field, and the reading is excluded once.
    assert _plan(replace(snapshot, objects=(general,)), audience=SHARED).excluded_rights == 1
