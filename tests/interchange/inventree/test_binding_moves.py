"""Bindings, plans and applies follow an object that an identity review merges, splits or retires."""

from collections.abc import Iterable, Sequence
from dataclasses import replace
from pathlib import Path
from typing import cast

import pytest
from sqlalchemy.engine import Connection

from kn.identity.events import Event, event
from kn.identity.journal import Journal as IdentityJournal
from kn.identity.model import (
    Assignment,
    ClassStated,
    Link,
    Merge,
    Mint,
    Payload,
    Reclassify,
    Retire,
    SourceKey,
    Split,
    Unlink,
)
from kn.identity.state import State, replay
from kn.interchange.inventree.export.current import OVERTAKEN, CurrentPlan, current, with_classes
from kn.interchange.inventree.export.errors import ExportError
from kn.interchange.inventree.export.model import WAITING, ExportPlan, plan_from_document
from kn.interchange.inventree.export.profile import ExportProfile
from kn.interchange.inventree.export.shapes import Remote
from kn.interchange.inventree.moves import open_moves, settle_bindings, waiting
from kn.interchange.ledger.model import Binding
from kn.interchange.ledger.validate import problems
from kn.interchange.load import load
from kn.interchange.sync.fold import fold
from kn.interchange.sync.journal import Journal
from kn.review.settle import settle
from tests.interchange.inventree.snapshot_edits import ROOT
from tests.interchange.inventree.test_write_export import (
    INSTANCE,
    NAME,
    Memory,
    _apply,
    _binding,
    _company_plan,
    _offer_snapshot,
    _plan,
)
from tests.interchange.ledger_fixture import RECORDED, kn

ORG, PART, OFFER = "core.organization", "core.manufacturer_part", "core.supplier_offer"
CLASSES = {"b1": ORG, "b2": PART, "b3": OFFER, "b4": ORG, "b5": ORG}
FAMILY, MODEL = "core.product_family", "core.product_model"
SERIES = "rating.a"


def _chain(payloads: Iterable[Payload]) -> list[Event]:
    found: list[Event] = []
    for payload in payloads:
        lifecycle = isinstance(payload, Merge | Retire | Split | Reclassify)
        found.append(
            event(
                payload,
                previous=found[-1] if found else None,
                occurred_at=RECORDED,
                actor="fixture",
                reason="Fixture",
                evidence="archive:r",
                decision_ref="fixture" if lifecycle else None,
            )
        )
    return found


def _events(*changes: Payload, classes: dict[str, str] = CLASSES) -> list[Event]:
    minted = [
        Mint(kn_id=kn(name), entity_class=class_id, anchor=SourceKey(source="fixture:x", key=name))
        for name, class_id in classes.items()
    ]
    return _chain((*minted, *changes))


def _merge(loser: str, survivor: str) -> Merge:
    return Merge(kn_id=kn(loser), survivor=kn(survivor))


def _company(name: str, key: str) -> Binding:
    return _binding("company", ORG, kn(name), key)


def _rating(name: str, key: str) -> Binding:
    return replace(
        _binding("parameter", "core.parameter_observation", kn(name), key), series=SERIES
    )


def _settled(data: Path, state: State, rows: Sequence[Binding]) -> list[tuple[str, ...]]:
    """The active bindings after the change. The ledger stays valid, and a repeat adds nothing."""
    journal = Journal(data, INSTANCE)
    journal.append([("binding", row) for row in rows])
    settle_bindings(data, state)
    assert settle_bindings(data, state) == 0
    found = fold(journal.read())
    assert problems(found, load(ROOT)) == []
    return sorted(
        (row.resource, row.counterpart_key, str(row.kn_id)[-2:], row.binding_version)
        for row in found.bindings
        if row.ended_at is None
    )


def test_the_bindings_of_a_merged_object_go_to_an_unbound_survivor(tmp_path: Path) -> None:
    state = replay(_events(_merge("b4", "b1")))
    found = _settled(tmp_path, state, [_company("b4", "9"), _rating("b4", "7")])
    assert found == [("company", "9", "b1", "2"), ("parameter", "7", "b1", "2")]
    assert open_moves(fold(Journal(tmp_path, INSTANCE).read())) == ()


def test_two_bound_objects_give_one_redirect_and_one_conflict(tmp_path: Path) -> None:
    state = replay(_events(_merge("b4", "b1")))
    rows = [_company("b1", "8"), _company("b4", "9"), _rating("b4", "7")]
    assert _settled(tmp_path, state, rows) == [("company", "8", "b1", "1")]
    ledger = fold(Journal(tmp_path, INSTANCE).read())
    (conflict,) = open_moves(ledger)
    assert (conflict.counterpart_key, conflict.other_counterpart_key) == ("9", "8")
    assert {row.redirect_kn_id for row in ledger.bindings if row.status == "redirected"} == {
        kn("b1")
    }
    assert waiting(ledger, state) == {kn("b1")}


def test_a_later_merge_moves_the_binding_again(tmp_path: Path) -> None:
    first = replay(_events(_merge("b4", "b1")))
    assert _settled(tmp_path, first, [_company("b4", "9")]) == [("company", "9", "b1", "2")]
    second = replay(_events(_merge("b4", "b1"), _merge("b1", "b5")))
    assert _settled(tmp_path, second, []) == [("company", "9", "b5", "3")]


def test_two_attachments_of_one_document_are_no_conflict(tmp_path: Path) -> None:
    document = "core.document_reference"
    state = replay(_events(_merge("b4", "b1"), classes={"b1": document, "b4": document}))
    rows = [
        _binding("attachment", document, kn(name), key) for name, key in (("b1", "8"), ("b4", "9"))
    ]
    assert _settled(tmp_path, state, rows) == [("attachment", "8", "b1", "1")]
    assert open_moves(fold(Journal(tmp_path, INSTANCE).read())) == ()


def test_a_plan_writes_nothing_about_an_object_that_waits() -> None:
    snapshot = replace(_offer_snapshot(), objects=_offer_snapshot().objects[:1])
    rows = (_company("b1", "8"),)
    remotes = (Remote("company", "8", {NAME: "Old"}),)
    assert _plan(snapshot, bindings=rows, remotes=remotes).conflicts != ()
    held = _plan(snapshot, bindings=rows, remotes=remotes, waiting=frozenset({kn("b1")}))
    assert (held.objects, held.conflicts) == ((), ())
    assert [(row.kn_id, row.reason) for row in held.blocked] == [(kn("b1"), WAITING)]


def test_a_plan_sends_no_reference_to_an_object_that_waits() -> None:
    """Apply refuses a plan that names such an object, so a plan must not contain one."""
    snapshot = _offer_snapshot()
    profile = ExportProfile(profile_id="supply", create_parts=True)
    rows = (_company("b1", "8"),)
    remotes = (Remote("company", "8", {NAME: "Seller"}),)
    given = {"bindings": rows, "remotes": remotes}
    assert _plan(snapshot, profile, **given).objects != ()
    held = _plan(snapshot, profile, **given, waiting=frozenset({kn("b1")}))
    assert held.objects == ()
    assert "missing part.manufacturer" in {row.reason for row in held.blocked}


def test_a_plan_names_only_active_objects() -> None:
    """The part and the offer name the merged company, and the offer is retired."""
    state = replay(_events(_merge("b1", "b4"), Retire(kn_id=kn("b3"))))
    base = _offer_snapshot()
    company, part, offer = base.objects
    stored = replace(
        base,
        objects=(
            replace(company, state="merged"),
            replace(company, kn_id=kn("b4")),
            part,
            replace(offer, state="retired"),
        ),
    )
    found = current(stored, state)
    assert [item.kn_id for item in found.objects] == [kn("b4"), kn("b2")]
    maker = {row.value["field_id"]: row.value["normalized"] for row in found.objects[1].attributes}
    assert maker["part.manufacturer"] == kn("b4")


def _journal(data: Path, *changes: Payload) -> None:
    journal = IdentityJournal(data)
    for value in _events(*changes)[len(journal.read()) :]:
        journal.append(value)


@pytest.mark.parametrize(
    "change",
    [
        _merge("b1", "b4"),
        Retire(kn_id=kn("b1")),
        Reclassify(kn_id=kn("b1"), added=FAMILY),
        Reclassify(kn_id=kn("b1"), added=FAMILY, ended=ORG),
    ],
)
def test_an_apply_refuses_a_plan_that_a_change_has_overtaken(
    tmp_path: Path, change: Payload
) -> None:
    plan = with_classes(_company_plan("Seller"), _offer_snapshot())
    assert plan_from_document(plan.document()) == plan
    _journal(tmp_path)
    CurrentPlan(plan, tmp_path)()
    _journal(tmp_path, change)
    with pytest.raises(ExportError, match=OVERTAKEN):
        CurrentPlan(plan, tmp_path)()


def test_an_apply_refuses_a_plan_about_an_object_that_waits(tmp_path: Path) -> None:
    rows = [("binding", _company("b1", "8")), ("binding", _company("b4", "9"))]
    Journal(tmp_path, INSTANCE).append(rows)
    _journal(tmp_path, _merge("b4", "b1"))
    settle_bindings(tmp_path, IdentityJournal(tmp_path).state())
    with pytest.raises(ExportError, match=OVERTAKEN):
        CurrentPlan(_company_plan("Seller"), tmp_path)()


def test_a_change_during_an_apply_stops_it_before_the_next_object(tmp_path: Path) -> None:
    plan = _two_companies()
    _journal(tmp_path)
    check = CurrentPlan(plan, tmp_path)

    class Merging(Memory):
        def create(self, resource: str, body: dict[str, object]) -> str:
            _journal(tmp_path, _merge("b4", "b5"))
            return super().create(resource, body)

    writer = Merging()
    with pytest.raises(ExportError, match=OVERTAKEN):
        _apply(tmp_path, plan, writer, require_current=check)
    assert [row.kn_id for row in fold(Journal(tmp_path, INSTANCE).read()).bindings] == [kn("b1")]


def _two_companies() -> ExportPlan:
    snapshot = _offer_snapshot()
    company = snapshot.objects[0]
    return _plan(replace(snapshot, objects=(company, replace(company, kn_id=kn("b4")))))


def test_a_new_binding_of_a_counterpart_object_keeps_the_ended_one(tmp_path: Path) -> None:
    """The plan found company 9 by its name after a change had closed its binding."""
    ended = replace(_company("b4", "9"), status="closed", ended_at=RECORDED)
    Journal(tmp_path, INSTANCE).append([("binding", ended)])
    plan = _company_plan("Seller")
    (planned,) = plan.objects
    found = replace(planned, action="update", counterpart_key="9")
    _apply(tmp_path, replace(plan, objects=(found,)), Memory())
    rows = fold(Journal(tmp_path, INSTANCE).read()).bindings
    assert [(row.kn_id, row.binding_version) for row in rows] == [(kn("b4"), "1"), (kn("b1"), "2")]


def _stated(name: str, *classes: str) -> list[Payload]:
    """More classes of an object, each stated by a linked record of its own."""
    found: list[Payload] = []
    for class_id in classes:
        record = SourceKey(source="fixture:x", key=name + class_id)
        found += [
            Link(record=record, kn_id=kn(name), method="existing_link"),
            ClassStated(kn_id=kn(name), entity_class=class_id, record=record),
        ]
    return found


def test_only_the_binding_of_an_ended_class_closes(tmp_path: Path) -> None:
    """The object is a part and an offer. Its rating belongs to the part, its price to the offer."""
    price = replace(
        _binding("supplier_price_break", "core.price_observation", kn("b2"), "5"), series=SERIES
    )
    rows = [
        _binding("manufacturer_part", PART, kn("b2"), "9"),
        _binding("part", PART, kn("b2"), "3"),
        _binding("supplier_part", OFFER, kn("b2"), "4"),
        price,
    ]
    both = _stated("b2", OFFER)
    kept = [("supplier_part", "4", "b2", "1"), ("supplier_price_break", "5", "b2", "1")]
    state = replay(_events(*both, Reclassify(kn_id=kn("b2"), ended=PART)))
    assert _settled(tmp_path, state, rows) == kept
    ledger = fold(Journal(tmp_path, INSTANCE).read())
    assert [(row.kind, row.resource) for row in open_moves(ledger)] == [
        ("review", "manufacturer_part"),
        ("review", "part"),
    ]
    assert waiting(ledger, state) == {kn("b2")}


def test_the_parameters_of_an_ended_class_close_with_one_conflict(tmp_path: Path) -> None:
    state = replay(_events(Reclassify(kn_id=kn("b1"), added=MODEL, ended=ORG)))
    assert _settled(tmp_path, state, [_company("b1", "9"), _rating("b1", "7")]) == []
    ledger = fold(Journal(tmp_path, INSTANCE).read())
    assert [row.resource for row in open_moves(ledger)] == ["company"]


def test_the_parameters_of_a_split_object_follow_its_binding(tmp_path: Path) -> None:
    record = SourceKey(source=f"fixture:{INSTANCE}", key="company:9")
    link = Link(record=record, kn_id=kn("b1"), method="minted")
    held = _events(link)[-1].event_id
    split = Split(
        kn_id=kn("b1"),
        successors=(kn("b4"), kn("b5")),
        assignments=(Assignment(item_id=held, successor=kn("b5")),),
    )
    state = replay(_events(link, split))
    found = _settled(tmp_path, state, [_company("b1", "9"), _rating("b1", "7")])
    assert found == [("company", "9", "b5", "2"), ("parameter", "7", "b5", "2")]
    assert open_moves(fold(Journal(tmp_path, INSTANCE).read())) == ()


def test_a_split_reads_only_the_record_of_its_own_instance(tmp_path: Path) -> None:
    records = [
        SourceKey(source=source, key="company:9")
        for source in ("fixture:other-instance", f"fixture:{INSTANCE}")
    ]
    links = [Link(record=record, kn_id=kn("b1"), method="minted") for record in records]
    held = [entry.event_id for entry in _events(*links)[-2:]]
    assignments = tuple(
        Assignment(item_id=key, successor=kn(name))
        for key, name in zip(held, ("b4", "b5"), strict=True)
    )
    split = Split(kn_id=kn("b1"), successors=(kn("b4"), kn("b5")), assignments=assignments)
    state = replay(_events(*links, split))
    assert _settled(tmp_path, state, [_company("b1", "9")]) == [("company", "9", "b5", "2")]


def test_an_unlinked_record_takes_the_binding_of_its_class_along(tmp_path: Path) -> None:
    """The settling of a change runs for an unlink too, and it needs no database for a binding."""
    record = SourceKey(source="fixture:family", key="1")
    before = (
        Link(record=record, kn_id=kn("b1"), method="existing_link"),
        ClassStated(kn_id=kn("b1"), entity_class=PART, record=record),
    )
    events = _events(*before, Unlink(record=record, kn_id=kn("b1")))
    journal = Journal(tmp_path, INSTANCE)
    rows = [_company("b1", "9"), _binding("manufacturer_part", PART, kn("b1"), "4")]
    journal.append([("binding", row) for row in rows])
    settle(cast(Connection, None), tmp_path, replay(events), events[-1:])
    active = [row.resource for row in fold(journal.read()).bindings if row.ended_at is None]
    assert active == ["company"]
