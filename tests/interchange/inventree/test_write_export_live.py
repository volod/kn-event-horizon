"""Live writes against the seeded InvenTree test stack. `make test-inventree` starts it."""

import os
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest

from kn.evidence.ranking import Audience
from kn.interchange.export.model import ObservationSnapshot, Reading, Snapshot
from kn.interchange.inventree.client import Client, ClientError, Endpoint
from kn.interchange.inventree.export.apply import apply_plan
from kn.interchange.inventree.export.choose import collect
from kn.interchange.inventree.export.creates import CreateLog
from kn.interchange.inventree.export.errors import ExportError, GoneError, RefusedError
from kn.interchange.inventree.export.http import HttpWriter
from kn.interchange.inventree.export.model import NAME_TAKEN, PLACE_TAKEN, ExportPlan
from kn.interchange.inventree.export.outdated import ended_fields
from kn.interchange.inventree.export.remote import (
    changed_metadata,
    counterpart_objects,
    with_metadata,
)
from kn.interchange.inventree.export.review import FieldHistory
from kn.interchange.inventree.imports.pages import parse
from kn.interchange.inventree.instance import Instance
from kn.interchange.inventree.session import Connection
from kn.interchange.sync.sent import sent_values
from tests.interchange.inventree.test_write_export import (
    AT,
    INSTANCE,
    NAME,
    ORIGIN,
    _adapter,
    _binding,
    _company_plan,
    _plan,
    _session,
    company_object,
)
from tests.interchange.ledger_fixture import kn
from tests.organization_roles import DISTRIBUTOR, MANUFACTURER, ROLE

pytestmark = pytest.mark.inventree
_PARTS = "/api/company/part/manufacturer/"
# A key that the test stack never gives.
_NO_KEY = "999999999"
_URL = "KN_TEST_INVENTREE_URL"
_CA = "KN_TEST_INVENTREE_CA_FILE"
_VIEW = "KN_TEST_INVENTREE_TOKEN_FILE"
_SEED = "KN_TEST_INVENTREE_SEED_TOKEN_FILE"


def test_a_view_only_token_cannot_create(tmp_path: Path) -> None:
    plan = _company_plan(f"KN export view {uuid4().hex[:12]}")
    with pytest.raises(ExportError) as caught:
        _apply_live(tmp_path, plan, _VIEW)
    assert caught.value.reason == "permission_denied"


def test_a_live_company_reads_back_and_a_second_apply_sends_nothing(tmp_path: Path) -> None:
    name = f"KN export {uuid4().hex[:12]}"
    plan = _company_plan(name)
    first = _apply_live(tmp_path, plan, _SEED)
    assert first.receipts[0].outcome == "read_back_equal"
    second = _apply_live(tmp_path, plan, _SEED)
    assert second.receipts == ()
    assert second.skipped == 1
    # Without a KN role the company states none, so the import treats it as a customer.
    (row,) = _companies(name)
    assert (row["is_manufacturer"], row["is_supplier"]) == (False, False)


def test_a_live_apply_stopped_after_its_create_resumes_with_one_object(tmp_path: Path) -> None:
    name = f"KN export {uuid4().hex[:12]}"
    plan = _company_plan(name)
    with pytest.raises(RuntimeError, match="stopped"):
        _apply_live(tmp_path, plan, _SEED, Stopping)
    resumed = _apply_live(tmp_path, plan, _SEED)
    assert {item.outcome for item in resumed.receipts} == {"read_back_equal"}
    (row,) = _companies(name)
    assert {item.counterpart_key for item in resumed.receipts} == {str(row["pk"])}


def test_a_live_edit_after_the_plan_stays_and_the_next_plan_lists_it(tmp_path: Path) -> None:
    name = f"KN export {uuid4().hex[:12]}"
    _apply_live(tmp_path, _live_plan(tmp_path, name, MANUFACTURER, create=True), _SEED)
    plan = _live_plan(tmp_path, f"{name} renamed", DISTRIBUTOR)
    (row,) = _companies(name)
    seed = _instance(_SEED)
    with Client(Endpoint(seed.url, seed.ca_file or Path(), seed.token_file)) as client:
        client.update(f"/api/company/{row['pk']}/", {"name": f"{name} edited"})
    result = _apply_live(tmp_path, plan, _SEED)
    assert [item.field_id for item in result.changed] == [NAME]
    # The flag still held what the plan shows, so its update was sent.
    assert [(item.field_id, item.outcome) for item in result.receipts] == [
        (ROLE, "read_back_equal")
    ]
    after = _live_plan(tmp_path, f"{name} renamed", DISTRIBUTOR)
    assert [(item.field_id, item.counterpart_value) for item in after.conflicts] == [
        (NAME, f"{name} edited")
    ]
    assert after.objects == ()


def test_the_live_instance_takes_a_company_for_a_part_only_with_its_flag(tmp_path: Path) -> None:
    """The scripted instance refuses a part in the same way. The seeded part gets its maker back."""
    name = f"KN export {uuid4().hex[:12]}"
    _apply_live(tmp_path, _company_plan(name), _SEED)
    (row,) = _companies(name)
    seed = _instance(_SEED)
    with Client(Endpoint(seed.url, seed.ca_file or Path(), seed.token_file)) as client:
        part = next(iter(client.items(_PARTS)))
        path, maker = f"{_PARTS}{part['pk']}/", {"manufacturer": part["manufacturer"]}
        try:
            with pytest.raises(ClientError, match="object does not exist"):
                client.update(path, {"manufacturer": row["pk"]})
            plan = _live_plan(tmp_path, name, MANUFACTURER, DISTRIBUTOR)
            result = _apply_live(tmp_path, plan, _SEED)
            assert [(item.field_id, item.outcome) for item in result.receipts] == [
                (ROLE, "read_back_equal")
            ]
            client.update(path, {"manufacturer": row["pk"]})
        finally:
            client.update(path, maker)
    (row,) = _companies(name)
    assert (row["is_manufacturer"], row["is_supplier"]) == (True, True)


def test_live_parameter_details_read_back_and_a_second_plan_writes_nothing(tmp_path: Path) -> None:
    """The JSON store of InvenTree gives the numbers of a condition set back as numbers."""
    name = f"KN export {uuid4().hex[:12]}"
    details: dict[str, object] = {
        "parameter.qualifier": "absolute_maximum",
        "parameter.conditions": {"temperature_k": 298.15, "load": 2, "rail": "io"},
        "parameter.min": "1.70",
        "parameter.max": "5",
        "parameter.normalized_unit": "V",
    }
    company = company_object(kn("b1"), Reading(NAME, "added", name, True, rights="permitted"))

    def planned(values: dict[str, object]) -> ExportPlan:
        stated = {"parameter.native_name": name, "parameter.raw_value": "5", **values}
        readings = tuple(
            Reading(field_id, "added", value, True, rights="permitted")
            for field_id, value in stated.items()
        )
        observed = ObservationSnapshot(
            "core.parameter_observation", company.kn_id, company.class_id, readings
        )
        snapshot = Snapshot("2026-06-15T00:00:00Z", (company,), (observed,))
        owners = _adapter().field_owners(INSTANCE, "owner_private")
        chosen, _ = collect(snapshot, _adapter(), owners, Audience(name="internal"))
        rows, sent = _session(tmp_path).rows(), sent_values(_session(tmp_path).journal.read())
        with Connection(_instance(_SEED)) as connection:
            listed = counterpart_objects(connection, _adapter())
            ended = ended_fields(chosen, rows.bindings, sent, owners)
            wanted = changed_metadata(chosen, rows.bindings, sent, ended)
            remotes = with_metadata(connection, _adapter(), listed, wanted)
        return _plan(snapshot, bindings=rows.bindings, remotes=remotes, last_writes=sent)

    result = _apply_live(tmp_path, planned(details), _SEED)
    assert {item.outcome for item in result.receipts} == {"read_back_equal"}
    assert {item.field_id for item in result.receipts} >= details.keys()
    again = planned(details)
    assert (again.objects, again.conflicts, again.blocked) == ((), (), ())
    changed = planned({**details, "parameter.conditions": {"temperature_k": 398.15}})
    assert [field.field_id for item in changed.objects for field in item.fields] == [
        "parameter.conditions"
    ]
    result = _apply_live(tmp_path, changed, _SEED)
    assert [item.outcome for item in result.receipts] == ["read_back_equal"]


def test_a_live_parameter_and_its_template_replace_the_ones_that_are_gone(tmp_path: Path) -> None:
    """The seed account may not delete, so the ledger names keys that InvenTree does not have."""
    name = f"KN export {uuid4().hex[:12]}"
    company = company_object(kn("b1"), Reading(NAME, "added", name, True, rights="permitted"))
    readings = tuple(
        Reading(field_id, "added", value, True, rights="permitted")
        for field_id, value in (
            ("parameter.native_name", name),
            ("parameter.raw_value", "5"),
            ("parameter.qualifier", "absolute_maximum"),
        )
    )
    observed = ObservationSnapshot(
        "core.parameter_observation", company.kn_id, company.class_id, readings
    )
    snapshot = Snapshot("2026-06-15T00:00:00Z", (company,), (observed,))

    def planned() -> ExportPlan:
        with Connection(_instance(_SEED)) as connection:
            remotes = counterpart_objects(connection, _adapter())
        rows, sent = _session(tmp_path).rows(), sent_values(_session(tmp_path).journal.read())
        return _plan(snapshot, bindings=rows.bindings, remotes=remotes, last_writes=sent)

    for item in planned().objects:
        if item.resource != "company":
            binding = _binding(item.resource, item.class_id, item.kn_id, _NO_KEY)
            kn_id = item.kn_id or None
            _session(tmp_path).bind(replace(binding, series=item.series, kn_id=kn_id))
    plan = planned()
    replaced = {item.resource: item.counterpart_key for item in plan.objects}
    assert replaced == {"company": None, "parameter": _NO_KEY, "parameter_template": _NO_KEY}
    result = _apply_live(tmp_path, plan, _SEED)
    assert {item.outcome for item in result.receipts} == {"read_back_equal"}
    assert (result.gone, result.changed, result.skipped) == ((), (), 0)
    rows = _session(tmp_path).rows().bindings
    assert sum(row.status == "counterpart_missing" for row in rows) == 2
    assert sum(row.ended_at is None for row in rows) == 3
    assert _apply_live(tmp_path, plan, _SEED).receipts == ()
    again = planned()
    assert (again.objects, again.conflicts, again.blocked) == ((), (), ())


def test_a_live_name_of_the_owner_and_a_second_reading_end_no_apply(tmp_path: Path) -> None:
    name = f"KN export {uuid4().hex[:12]}"
    taken = f"{name} taken"
    company = company_object(kn("b1"), Reading(NAME, "added", name, True, rights="permitted"))

    def reading(called: str, raw: str, **details: str) -> ObservationSnapshot:
        stated = {
            "parameter.native_name": called,
            "parameter.raw_value": raw,
            "parameter.unit": "V",
            **{f"parameter.{key}": value for key, value in details.items()},
        }
        conditions = {"parameter": called, "raw": raw}
        return ObservationSnapshot(
            "core.parameter_observation",
            company.kn_id,
            company.class_id,
            tuple(
                Reading(key, "added", value, True, conditions=conditions, rights="permitted")
                for key, value in stated.items()
            ),
        )

    limit = reading(name, "9", qualifier="absolute_maximum")
    observations = (limit, reading(name, "5"), reading(taken.upper(), "3"))
    snapshot = Snapshot("2026-06-15T00:00:00Z", (company,), observations)

    def planned() -> ExportPlan:
        with Connection(_instance(_SEED)) as connection:
            remotes = counterpart_objects(connection, _adapter())
        session = _session(tmp_path)
        started = CreateLog(session.journal.path.parent).keys()
        rows, sent = session.rows(), sent_values(session.journal.read())
        return _plan(
            snapshot, bindings=rows.bindings, remotes=remotes, last_writes=sent, started=started
        )

    with Connection(_instance(_SEED)) as connection:
        HttpWriter(connection, _adapter()).create("parameter_template", {"name": taken})
    reasons = sorted([NAME_TAKEN, PLACE_TAKEN])
    plan = planned()
    assert sorted(item.reason for item in plan.blocked) == reasons
    result = _apply_live(tmp_path, plan, _SEED)
    assert {item.outcome for item in result.receipts} == {"read_back_equal"}
    again = planned()
    assert (again.objects, again.conflicts) == ((), ())
    assert sorted(item.reason for item in again.blocked) == reasons
    rows = {row.resource: row.counterpart_key for row in _session(tmp_path).rows().bindings}
    owner = {"model_type": "company.company", "model_id": int(rows["company"])}
    template = int(rows["parameter_template"])
    with Connection(_instance(_SEED)) as connection:
        writer = HttpWriter(connection, _adapter())
        assert writer.current("parameter", rows["parameter"], "parameter.raw_value", "") == '"5"'
        # What the scripted instance of the other tests refuses.
        refused: tuple[tuple[str, dict[str, object]], ...] = (
            ("parameter", {"template": template, **owner, "data": "9"}),
            ("parameter_template", {"name": name.upper()}),
            ("parameter_template", {"name": "n" * 101}),
            ("parameter_template", {"name": f"{name} unit", "units": "V" * 26}),
            ("parameter_template", {"name": f"{name} unit", "units": "VAC"}),
        )
        for resource, body in refused:
            with pytest.raises(RefusedError):
                writer.create(resource, body)


def test_a_live_refusal_leaves_out_one_object(tmp_path: Path) -> None:
    """A unit that the instance does not know, a name that the owner enters after the plan, and then a
    value outside the choices that the owner gave a template of KN."""
    name = f"KN export {uuid4().hex[:12]}"
    company = company_object(kn("b1"), Reading(NAME, "added", name, True, rights="permitted"))

    def reading(called: str, raw: str, unit: str) -> ObservationSnapshot:
        stated = {
            "parameter.native_name": called,
            "parameter.raw_value": raw,
            "parameter.unit": unit,
        }
        return ObservationSnapshot(
            "core.parameter_observation",
            company.kn_id,
            company.class_id,
            tuple(
                Reading(key, "added", value, True, conditions={"name": called}, rights="permitted")
                for key, value in stated.items()
            ),
        )

    def planned(raw: str) -> ExportPlan:
        observations = (
            reading(f"{name} mains", "230", "VAC"),
            reading(f"{name} taken", "3", "V"),
            reading(f"{name} supply", raw, "V"),
        )
        with Connection(_instance(_SEED)) as connection:
            remotes = counterpart_objects(connection, _adapter())
        session = _session(tmp_path)
        return _plan(
            Snapshot("2026-06-15T00:00:00Z", (company,), observations),
            bindings=session.rows().bindings,
            remotes=remotes,
            last_writes=sent_values(session.journal.read()),
            history=FieldHistory.of(session.rows(), ()),
            started=CreateLog(session.journal.path.parent).keys(),
        )

    plan = planned("5")
    with Connection(_instance(_SEED)) as connection:
        HttpWriter(connection, _adapter()).create("parameter_template", {"name": f"{name} taken"})
    result = _apply_live(tmp_path, plan, _SEED)
    template = "parameter_template"
    assert sorted((item.resource, item.fields) for item in result.refused) == [
        (template, ("name",)),
        (template, ("units",)),
    ]
    assert [item.resource for item in result.waiting] == ["parameter", "parameter"]
    assert {item.outcome for item in result.receipts} == {"read_back_equal"}
    again = _apply_live(tmp_path, plan, _SEED)
    assert (again.receipts, again.refused) == ((), result.refused)
    after = planned("5")
    assert [item.reason for item in after.blocked] == [NAME_TAKEN]
    bound = {row.resource: row.counterpart_key for row in _session(tmp_path).rows().bindings}
    seed = _instance(_SEED)
    with Client(Endpoint(seed.url, seed.ca_file or Path(), seed.token_file)) as client:
        client.update(f"/api/parameter/template/{bound[template]}/", {"choices": "5, 7"})
    result = _apply_live(tmp_path, planned("9"), _SEED)
    assert [(item.resource, item.fields) for item in result.refused] == [
        (template, ("units",)),
        ("parameter", ("data",)),
    ]
    with Connection(seed) as connection:
        writer = HttpWriter(connection, _adapter())
        assert writer.current("parameter", bound["parameter"], "parameter.raw_value", "") == '"5"'


def test_a_live_locked_part_refuses_a_parameter_without_naming_a_field() -> None:
    seed = _instance(_SEED)
    name = f"KN export {uuid4().hex[:12]}"
    with (
        Client(Endpoint(seed.url, seed.ca_file or Path(), seed.token_file)) as client,
        Connection(seed) as connection,
    ):
        writer = HttpWriter(connection, _adapter())
        template = int(writer.create("parameter_template", {"name": name}))
        part = next(iter(client.items("/api/part/")))
        path = f"/api/part/{part['pk']}/"
        owner = {"model_type": "part.part", "model_id": part["pk"]}
        client.update(path, {"locked": True})
        try:
            with pytest.raises(RefusedError) as refused:
                writer.create("parameter", {"template": template, **owner, "data": "9"})
        finally:
            client.update(path, {"locked": False})
    assert refused.value.fields == ()


def test_the_live_instance_answers_404_for_what_is_gone() -> None:
    with Connection(_instance(_SEED)) as connection:
        writer = HttpWriter(connection, _adapter())
        for resource in ("supplier_price_break", "parameter", "parameter_template"):
            mapping = _adapter().resource(resource)
            assert mapping is not None
            page = parse(connection.get(mapping.endpoint, {"limit": 1, "offset": 0}).body)
            assert writer.exists(resource, str(page.items[0]["pk"]))
            assert not writer.exists(resource, _NO_KEY)
        with pytest.raises(GoneError):
            writer.current("parameter", _NO_KEY, "parameter.max", "null")
        # The list filter of a parent that is gone answers 400, so its object is not there either.
        assert writer.find("supplier_price_break", {"part": int(_NO_KEY)}, "") == ()


def _live_plan(data_dir: Path, name: str, *roles: str, create: bool = False) -> ExportPlan:
    """A plan of one company, compared with what the live list returns."""
    rows = _session(data_dir).rows()
    remotes = ()
    if not create:
        with Connection(_instance(_SEED)) as connection:
            remotes = counterpart_objects(connection, _adapter())
    readings = tuple(
        Reading(field_id, "added", value, True, rights="permitted")
        for field_id, value in ((NAME, name), *((ROLE, role) for role in roles))
    )
    company = company_object(kn("b1"), *readings)
    return _plan(
        Snapshot("2026-06-15T00:00:00Z", (company,)),
        bindings=rows.bindings,
        remotes=remotes,
        last_writes=sent_values(_session(data_dir).journal.read()),
    )


class Stopping(HttpWriter):
    """Stops the apply between the create and the binding, as a killed process would."""

    def metadata(self, model: str, key: str, kn_id: str, version: str) -> None:
        raise RuntimeError("stopped")


def _companies(name: str) -> list[dict[str, object]]:
    seed = _instance(_SEED)
    with Client(Endpoint(seed.url, seed.ca_file or Path(), seed.token_file)) as client:
        return list(client.items("/api/company/", name=name))


def _apply_live(data_dir: Path, plan, token_name: str, writer: type[HttpWriter] = HttpWriter):
    instance = _instance(token_name)
    with Connection(instance) as connection:
        return apply_plan(
            plan,
            session=_session(data_dir),
            writer=writer(connection, _adapter()),
            adapter=_adapter(),
            owners=_adapter().field_owners(INSTANCE, "owner_private"),
            at=AT,
            origin=ORIGIN,
            record_reviews=lambda items: None,
            require_current=lambda: None,
        )


def _instance(token_name: str) -> Instance:
    url = os.environ.get(_URL, "")
    ca_file = os.environ.get(_CA, "")
    token_file = os.environ.get(token_name, "")
    if not (url and ca_file and token_file):
        pytest.skip("no InvenTree test stack; run make test-inventree")
    if url.rstrip("/").endswith("/api"):
        url = url.rstrip("/")[:-4]
    return Instance(
        INSTANCE,
        "microelectronics:fixture",
        url.rstrip("/"),
        Path(ca_file),
        Path(token_file),
        30,
        2_000_000,
        1,
        "0" * 64,
    )
