"""Apply over the real HTTP writer against a scripted instance: planted failures and resume."""

from pathlib import Path

import pytest

from kn.evidence.ranking import Audience
from kn.interchange.export.model import ObjectSnapshot, Reading, Snapshot
from kn.interchange.inventree.export import prepare
from kn.interchange.inventree.export.apply import ApplyResult, apply_plan
from kn.interchange.inventree.export.errors import ExportError
from kn.interchange.inventree.export.http import HttpWriter
from kn.interchange.inventree.session import Connection, Usage
from kn.interchange.inventree.snapshots import sealed
from tests.interchange.inventree.snapshot_edits import ROOT, edited
from tests.interchange.inventree.test_write_export import (
    AT,
    INSTANCE,
    NAME,
    ORIGIN,
    _adapter,
    _plan,
    _session,
)
from tests.interchange.inventree.write_site import WriteSite, instance
from tests.interchange.ledger_fixture import kn

COMPANIES = "/api/company/"
WEBSITE = "organization.website"
ROLE = "organization.role"
_AS_OF = "2026-06-15T00:00:00Z"


@pytest.fixture
def site(monkeypatch: pytest.MonkeyPatch) -> WriteSite:
    result = WriteSite(_adapter())
    result.install(monkeypatch)
    return result


def test_an_apply_stopped_after_a_create_resumes_without_a_second_object(
    tmp_path: Path, site: WriteSite
) -> None:
    plan = _company(name="KN Resume", website="https://resume.example")
    # The token is revoked between the create and the binding.
    site.fail("PATCH", "/api/metadata/company/", 401)
    with pytest.raises(ExportError) as stopped:
        _apply(tmp_path, plan)
    assert stopped.value.reason == "auth_failed"
    assert len(site.created(COMPANIES)) == 1
    result = _apply(tmp_path, plan)
    assert [row["name"] for row in site.created(COMPANIES)] == ["KN Resume"]
    key = site.created(COMPANIES)[0]["pk"]
    assert site.metadata["company", key]["kn"]["kn_id"] == kn("b1")
    assert {item.counterpart_key for item in result.receipts} == {str(key)}
    assert {item.outcome for item in result.receipts} == {"read_back_equal"}
    again = _apply(tmp_path, plan)
    assert (again.receipts, len(site.created(COMPANIES))) == ((), 1)


def test_a_create_whose_reply_was_lost_is_found_and_not_sent_again(
    tmp_path: Path, site: WriteSite
) -> None:
    plan = _company(name="KN Lost Reply")
    site.fail("POST", COMPANIES, 502, after=True)
    with pytest.raises(ExportError) as stopped:
        _apply(tmp_path, plan)
    assert stopped.value.reason == "transient_network"
    assert len(site.created(COMPANIES)) == 1
    _apply(tmp_path, plan)
    assert len(site.created(COMPANIES)) == 1
    assert site.requests.count(("POST", COMPANIES)) == 1


def test_a_create_that_never_arrived_is_sent_on_resume(tmp_path: Path, site: WriteSite) -> None:
    plan = _company(name="KN Not Arrived")
    site.fail("POST", COMPANIES, 503)
    with pytest.raises(ExportError):
        _apply(tmp_path, plan)
    assert site.created(COMPANIES) == []
    _apply(tmp_path, plan)
    assert [row["name"] for row in site.created(COMPANIES)] == ["KN Not Arrived"]


def test_a_locked_object_stops_apply_and_names_the_lock(tmp_path: Path, site: WriteSite) -> None:
    site.fail("PATCH", COMPANIES, 409)
    with pytest.raises(ExportError) as stopped:
        _apply(tmp_path, _company(name="KN Locked"))
    assert stopped.value.reason == "permission_denied"
    assert "locked" in stopped.value.hint
    # A locked part refuses a parameter with 400 on InvenTree 1.7.6.
    site.fail("PATCH", COMPANIES, 400)
    (tmp_path / "other").mkdir()
    with pytest.raises(ExportError) as refused:
        _apply(tmp_path / "other", _company(name="KN Refused"))
    assert refused.value.reason == "payload_invalid"
    assert "locked" in refused.value.hint


def test_a_supplier_role_is_written_to_its_own_flag(tmp_path: Path, site: WriteSite) -> None:
    result = _apply(tmp_path, _company(name="KN Seller", role="distributor"))
    row = site.created(COMPANIES)[0]
    assert (row["is_supplier"], row["is_manufacturer"]) == (True, False)
    assert {item.outcome for item in result.receipts} == {"read_back_equal"}


def test_a_new_manufacturer_is_not_left_a_supplier_by_default(
    tmp_path: Path, site: WriteSite
) -> None:
    result = _apply(tmp_path, _company(name="KN Maker", role="manufacturer"))
    row = site.created(COMPANIES)[0]
    assert (row["is_manufacturer"], row["is_supplier"]) == (True, False)
    assert {item.outcome for item in result.receipts} == {"read_back_equal"}


def test_a_name_that_inventree_trims_reads_back_equal(tmp_path: Path, site: WriteSite) -> None:
    result = _apply(tmp_path, _company(name="  KN Padded  "))
    assert site.created(COMPANIES)[0]["name"] == "KN Padded"
    assert {item.outcome for item in result.receipts} == {"read_back_equal"}


def test_an_object_found_by_its_natural_key_is_bound_and_not_created(
    tmp_path: Path, site: WriteSite
) -> None:
    # The owner entered the company without a website, so KN may fill it in.
    site.objects[COMPANIES][9] = {"pk": 9, "name": "KN Known", "website": ""}
    plan = _company(name="KN Known", website="https://new.example", remote=True)
    assert [(item.action, item.counterpart_key) for item in plan.objects] == [("update", "9")]
    assert plan.estimate["metadata"] == 2, "binding reads and writes the metadata"
    result = _apply(tmp_path, plan)
    assert list(site.objects[COMPANIES]) == [9]
    assert site.objects[COMPANIES][9]["website"] == "https://new.example"
    assert site.metadata["company", 9]["kn"]["kn_id"] == kn("b1")
    assert {item.counterpart_key for item in result.receipts} == {"9"}


def test_a_plan_does_not_read_an_instance_whose_schema_broke(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    broken = sealed(edited([{"edit": "remove_field", "resource": "company", "field": "name"}]))

    class Probed:
        def snapshot(self) -> object:
            return broken

    def listed(*_args: object, **_options: object) -> None:
        raise AssertionError("the plan read a drifted instance")

    monkeypatch.setattr(prepare, "resolve_instance", lambda *_args: instance(tmp_path))
    monkeypatch.setattr(prepare, "probe", lambda *_args, **_options: Probed())
    monkeypatch.setattr(prepare, "Connection", listed)
    with pytest.raises(ExportError) as refused:
        prepare.plan_export(ROOT, tmp_path, "vl-itree", "supply", Audience(name="internal"))
    assert refused.value.reason == "schema_drift"


def _company(
    *, name: str, website: str | None = None, role: str | None = None, remote: bool = False
):
    readings = [Reading(NAME, "added", name, True, rights="permitted")]
    if website is not None:
        readings.append(Reading(WEBSITE, "added", website, True, rights="permitted"))
    if role is not None:
        readings.append(Reading(ROLE, "added", role, True, rights="permitted"))
    snapshot = Snapshot(
        _AS_OF, (ObjectSnapshot(kn("b1"), "core.organization", "active", readings=tuple(readings)),)
    )
    if not remote:
        return _plan(snapshot)
    from kn.interchange.inventree.export.build import Remote

    found = Remote("company", "9", {NAME: name})
    return _plan(snapshot, remotes=(found,))


def _apply(data_dir: Path, plan, usage: Usage | None = None) -> ApplyResult:
    with Connection(instance(data_dir), usage) as connection:
        return apply_plan(
            plan,
            session=_session(data_dir),
            writer=HttpWriter(connection, _adapter()),
            adapter=_adapter(),
            owners=_adapter().field_owners(INSTANCE, "owner_private"),
            at=AT,
            origin=ORIGIN,
            record_reviews=lambda items: None,
        )


def test_a_company_with_both_roles_holds_the_role_kn_wrote(tmp_path: Path, site: WriteSite) -> None:
    from kn.interchange.inventree.export.remote import counterpart_objects
    from kn.interchange.load import load

    _apply(tmp_path, _company(name="KN Both", role="distributor"))
    key = site.created(COMPANIES)[0]["pk"]
    site.objects[COMPANIES][key]["is_manufacturer"] = True
    with Connection(instance(tmp_path)) as connection:
        remotes = counterpart_objects(connection, _adapter(), load(ROOT))
    binding = _session(tmp_path).rows().bindings[0]
    plan = _plan(
        Snapshot(
            _AS_OF,
            (
                ObjectSnapshot(
                    kn("b1"),
                    "core.organization",
                    "active",
                    readings=(
                        Reading(NAME, "added", "KN Both", True, rights="permitted"),
                        Reading(ROLE, "added", "distributor", True, rights="permitted"),
                    ),
                ),
            ),
        ),
        bindings=(binding,),
        remotes=remotes,
        last_writes={
            ("company", str(key), ROLE): "distributor",
            ("company", str(key), NAME): "KN Both",
        },
    )
    assert (plan.objects, plan.conflicts) == ((), ())
