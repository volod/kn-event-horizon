"""One KN object bound to several resources of one counterpart keeps them apart."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from kn.interchange.ledger import project
from kn.interchange.ledger.errors import LedgerError
from kn.interchange.ledger.model import Binding, FieldOwner
from kn.interchange.load import load
from kn.interchange.sync.compare import snapshot
from kn.interchange.sync.model import Decision, Observation, Write
from kn.interchange.sync.receipts import visible_receipts
from kn.interchange.sync.session import Session
from tests.interchange.ledger_fixture import (
    ACTIVE,
    BOUND,
    CLASS_ID,
    COUNTERPART,
    RECORDED,
    RESOURCE,
    SECOND_RESOURCE,
    claim,
    kn,
    representative,
)

ROOT = Path(__file__).resolve().parents[2]
FIELD = "part.mpn"
OTHER_CLASS = "core.product_model"
RESOURCES = (RESOURCE, SECOND_RESOURCE)


class Store:
    """A counterpart that keeps one value per resource, key and field."""

    def __init__(self) -> None:
        self.values: dict[tuple[str, str, str], str] = {}
        self.writes = 0

    def write(self, resource: str, key: str, field_id: str, value: str) -> None:
        self.writes += 1
        self.values[(resource, key, field_id)] = value

    def read(self, resource: str, key: str, field_id: str) -> str:
        return self.values[(resource, key, field_id)]


def _binding(resource: str, key: str = "11", suffix: str = "a1") -> Binding:
    return Binding(
        counterpart_id=COUNTERPART,
        resource=resource,
        class_id=CLASS_ID,
        counterpart_key=key,
        kn_id=kn(suffix),
        binding_version="1",
        bound_at=BOUND,
        status="active",
        redirect_state="none",
        redirect_kn_id=None,
        ended_at=None,
        rights="permitted",
        provenance=claim(suffix),
    )


def _owner(resource: str, owner: str) -> FieldOwner:
    return FieldOwner(COUNTERPART, resource, CLASS_ID, FIELD, owner, "permitted")


def _session(tmp: Path) -> Session:
    return Session(tmp, COUNTERPART, load(ROOT), claim("sync"))


def _changed(session: Session, binding: Binding, field_id: str = FIELD) -> Decision:
    return session.observe(
        Observation(binding, field_id, "a", "a", "c", None, "third_party", "first_party", RECORDED)
    )


def _write(binding: Binding) -> Write:
    return Write(
        binding, FIELD, "kn", snapshot("1", "old"), snapshot("2", "new"), RECORDED, "permitted"
    )


def _refused(error: pytest.ExceptionInfo[LedgerError]) -> set[tuple[str, str]]:
    return {(item.rule, item.hint) for item in error.value.diagnostics}


def test_one_object_binds_to_two_resources_and_once_to_each(tmp_path: Path) -> None:
    session = _session(tmp_path)
    bindings = [_binding(resource) for resource in RESOURCES]
    for binding in bindings:
        session.bind(binding)
    for resource in RESOURCES:
        with pytest.raises(LedgerError) as subject:
            session.bind(_binding(resource, "12"))
        assert subject.value.rule == "duplicate_binding"
        with pytest.raises(LedgerError) as taken:
            session.bind(_binding(resource, "11", "a2"))
        assert taken.value.rule == "duplicate_binding"
    assert session.rows().bindings == tuple(bindings)
    projected = project(session.rows(), load(ROOT))["bindings"]
    assert {(row["resource"], row["class_id"], row["kn_id"]) for row in projected} == {
        (resource, CLASS_ID, kn("a1")) for resource in RESOURCES
    }
    assert len({row["binding_id"] for row in projected}) == 2


def test_each_resource_has_its_own_owner_of_one_field(tmp_path: Path) -> None:
    session = _session(tmp_path)
    for resource, owner in zip(RESOURCES, ("kn", "counterpart"), strict=True):
        session.bind(_binding(resource))
        session.own(_owner(resource, owner))
        other = "counterpart" if owner == "kn" else "kn"
        with pytest.raises(LedgerError) as second:
            session.own(_owner(resource, other))
        assert second.value.rule == "ownership"
    assert _changed(session, _binding(RESOURCE)).action == "review"
    assert _changed(session, _binding(SECOND_RESOURCE)).action == "claim"
    with pytest.raises(LedgerError) as refused:
        session.perform(Store(), _write(_binding(SECOND_RESOURCE)))
    assert refused.value.rule == "ownership"
    assert {(item.resource, item.class_id) for item in session.claims()} == {
        (resource, CLASS_ID) for resource in RESOURCES
    }
    (conflict,) = session.rows().conflicts
    assert (conflict.resource, conflict.class_id) == (RESOURCE, CLASS_ID)
    projected = project(session.rows(), load(ROOT))
    assert {(row["resource"], row["owner"]) for row in projected["field_owners"]} == {
        (RESOURCE, "kn"),
        (SECOND_RESOURCE, "counterpart"),
    }
    assert len(projected["field_sync"]) == 2


def test_one_change_is_written_to_each_resource_and_replays(tmp_path: Path) -> None:
    session = _session(tmp_path)
    store = Store()
    for resource in RESOURCES:
        session.bind(_binding(resource))
        session.own(_owner(resource, "kn"))
        receipt = session.perform(store, _write(_binding(resource)))
        assert (receipt.resource, receipt.class_id) == (resource, CLASS_ID)
        session.perform(store, _write(_binding(resource)))
    assert store.writes == 2
    assert set(store.values) == {(resource, "11", FIELD) for resource in RESOURCES}
    first = project(session.rows(), load(ROOT))
    assert project(_session(tmp_path).rows(), load(ROOT)) == first
    for table in ("bindings", "field_owners", "field_sync", "plan_operations", "receipts"):
        assert len(first[table]) == 2, table
    shown = visible_receipts(tmp_path, {kn("a1")})
    assert {(row["resource"], row["class_id"]) for row in shown} == {
        (resource, CLASS_ID) for resource in RESOURCES
    }


def test_one_change_written_to_two_objects_replays(tmp_path: Path) -> None:
    session = _session(tmp_path)
    session.own(_owner(RESOURCE, "kn"))
    store = Store()
    for key, suffix in (("11", "a1"), ("12", "a2")):
        binding = _binding(RESOURCE, key, suffix)
        session.bind(binding)
        session.perform(store, _write(binding))
    projected = project(session.rows(), load(ROOT))
    assert len(projected["plans"]) == len(projected["receipts"]) == 2


def test_a_merge_redirects_within_one_resource(tmp_path: Path) -> None:
    session = _session(tmp_path)
    for resource in RESOURCES:
        session.bind(_binding(resource, "11", "a1"))
        session.bind(_binding(resource, "12", "a2"))
    with pytest.raises(LedgerError) as crossed:
        session.merge(
            _binding(RESOURCE, "11", "a1"),
            _binding(SECOND_RESOURCE, "12", "a2"),
            kn("a1"),
            RECORDED,
        )
    assert crossed.value.rule == "duplicate_binding"
    for resource in RESOURCES:
        session.merge(
            _binding(resource, "11", "a1"), _binding(resource, "12", "a2"), kn("a1"), RECORDED
        )
    rows = session.rows()
    redirected = [item for item in rows.bindings if item.status == "redirected"]
    assert {(item.resource, item.counterpart_key) for item in redirected} == {
        (resource, "12") for resource in RESOURCES
    }
    assert {item.resource for item in rows.conflicts} == set(RESOURCES)
    project(rows, load(ROOT))


@pytest.mark.parametrize("resource", [CLASS_ID, "", "Part", "part key"])
def test_a_resource_is_a_counterpart_name_and_not_a_class(tmp_path: Path, resource: str) -> None:
    session = _session(tmp_path)
    with pytest.raises(LedgerError) as bound:
        session.bind(_binding(resource))
    with pytest.raises(LedgerError) as owned:
        session.own(_owner(resource, "kn"))
    for error in (bound, owned):
        assert _refused(error) == {("key", "name a counterpart resource")}
    assert session.journal.read() == ()


def test_a_session_refuses_a_class_that_does_not_fit(tmp_path: Path) -> None:
    session = _session(tmp_path)
    binding = _binding(SECOND_RESOURCE)
    with pytest.raises(LedgerError) as unknown:
        session.bind(replace(binding, class_id=SECOND_RESOURCE))
    assert _refused(unknown) == {("reference", "name an interchange class")}
    with pytest.raises(LedgerError) as foreign:
        session.own(replace(_owner(SECOND_RESOURCE, "kn"), class_id=OTHER_CLASS))
    assert _refused(foreign) == {("reference", "name a field of this class")}
    session.bind(binding)
    model = next(
        item.field_id for item in load(ROOT).fields_by_id.values() if OTHER_CLASS in item.classes
    )
    session.own(replace(_owner(SECOND_RESOURCE, "kn"), class_id=OTHER_CLASS, field_id=model))
    before = session.journal.read()
    with pytest.raises(LedgerError) as observed:
        _changed(session, binding, model)
    assert observed.value.rule == "ownership"
    assert session.journal.read() == before


@pytest.mark.parametrize("table", ["sync", "operations", "conflicts", "receipts"])
def test_replay_refuses_a_row_of_another_class_than_its_binding(table: str) -> None:
    catalog = load(ROOT)
    rows = representative(catalog)
    items = list(getattr(rows, table))
    items[0] = replace(items[0], class_id=OTHER_CLASS)
    with pytest.raises(LedgerError) as error:
        project(replace(rows, **{table: tuple(items)}), catalog)
    assert ("reference", "use the binding class") in _refused(error)


def test_replay_refuses_a_second_active_binding_in_either_resource() -> None:
    catalog = load(ROOT)
    rows = representative(catalog)
    active = [item for item in rows.bindings if item.status == "active"]
    assert {(item.resource, item.counterpart_key, item.kn_id) for item in active} == {
        (resource, ACTIVE, kn("a1")) for resource in RESOURCES
    }
    for item in active:
        extra = replace(item, counterpart_key="part:1999")
        with pytest.raises(LedgerError) as error:
            project(replace(rows, bindings=(*rows.bindings, extra)), catalog)
        assert error.value.rule == "duplicate_binding"


def test_a_journal_line_without_the_class_is_refused(tmp_path: Path) -> None:
    session = _session(tmp_path)
    session.bind(_binding(RESOURCE))
    path = session.journal.path
    line = json.loads(path.read_text(encoding="ascii"))
    del line["body"]["class_id"]
    path.write_text(json.dumps(line, sort_keys=True, separators=(",", ":")) + "\n", "ascii")
    with pytest.raises(ValueError, match="invalid exchange ledger"):
        session.rows()
