"""The next plan reads what a reviewer decided about a conflict, and nothing else writes it."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from kn.evidence.reviews import ReviewItem
from kn.identity.state import replay
from kn.interchange.export.model import ObjectSnapshot, Reading, Snapshot
from kn.interchange.inventree.export.apply import ApplyResult, apply_plan
from kn.interchange.inventree.export.build import Remote
from kn.interchange.inventree.export.model import ExportPlan
from kn.interchange.inventree.export.review import FieldHistory, verdicts
from kn.interchange.inventree.export.store import load_plan, save_plan
from kn.interchange.inventree.moves import settle_bindings
from kn.interchange.ledger.keys import value_text
from kn.interchange.sync.sent import sent_values
from kn.review.model import Choice, Decision, ItemRecord, Request, digest
from kn.review.protocol import decide
from tests.interchange.inventree.test_binding_moves import _events, _merge
from tests.interchange.inventree.test_write_export import (
    _AS_OF,
    INSTANCE,
    NAME,
    ORIGIN,
    Memory,
    _adapter,
    _plan,
    _session,
)
from tests.interchange.ledger_fixture import kn
from tests.review.test_protocol import reviewer, target

START = datetime(2026, 6, 15, tzinfo=UTC)
KN, EDIT = "KN Export", "Owner Edit"


class Exchange:
    """One company of KN and its counterpart. Each step takes a later moment."""

    def __init__(self, data: Path) -> None:
        self.data = data
        self.at = START
        self.writer = Memory()
        self.decisions: list[Decision] = []
        self.opened: list[ReviewItem] = []
        self.kn = KN
        self.holder = "b1"
        self.apply(self._built(()))

    @property
    def counterpart(self) -> str:
        return str(json.loads(self.writer.read("company", "1", NAME, "")))

    def edit(self, value: str) -> None:
        self.writer._values["company", "1", NAME] = value_text(value)

    def plan(self) -> ExportPlan:
        return self._built((Remote("company", "1", {NAME: self.counterpart}),))

    def _built(self, remotes: tuple[Remote, ...]) -> ExportPlan:
        rows = _session(self.data).rows()
        reading = Reading(NAME, "added", self.kn, True, rights="permitted")
        company = ObjectSnapshot(
            kn(self.holder), "core.organization", "active", readings=(reading,)
        )
        return _plan(
            Snapshot(_AS_OF, (company,)),
            remotes=remotes,
            bindings=rows.bindings,
            last_writes=sent_values(_session(self.data).journal.read()),
            history=FieldHistory.of(rows, self.decisions),
        )

    def apply(self, plan: ExportPlan) -> ApplyResult:
        self.at += timedelta(hours=1)
        self.opened = []
        return apply_plan(
            plan,
            session=_session(self.data),
            writer=self.writer,
            adapter=_adapter(),
            owners=_adapter().field_owners(INSTANCE, "owner_private"),
            at=self.at,
            origin=ORIGIN,
            record_reviews=self.opened.extend,
            require_current=lambda: None,
        )

    def merge(self) -> None:
        """A review merges the company into one that has no counterpart."""
        settle_bindings(self.data, replay(_events(_merge(self.holder, "b4"))))
        self.holder = "b4"

    def conflict(self) -> ReviewItem:
        """Plan and apply a conflict, and return the item it opens. Nothing is written."""
        sent = list(self.writer.writes)
        plan = self.plan()
        assert len(plan.conflicts) == 1 and plan.objects == ()
        self.apply(plan)
        assert self.writer.writes == sent
        (item,) = self.opened
        return item

    def decide(self, item: ReviewItem, outcome: str, *after: Decision) -> Decision:
        self.at += timedelta(hours=1)
        request = Request(
            request_id=f"{outcome}-{self.at.isoformat()}",
            target=target(version=digest(item.key)),
            queue=Choice(
                item_id=item.key,
                kind=item.kind,
                candidates=item.candidates,
                selected=item.candidates[0],
                record=ItemRecord(
                    **{name: getattr(item, name) for name in ItemRecord.model_fields}
                ),
            ),
            outcome=outcome,
            performed_at=self.at,
            reason="Compared fixture values",
            evidence="review:fixture",
            predecessors=tuple(event.decision_id for event in after),
        )
        event = decide(request, reviewer(), self.at)
        self.decisions.append(event)
        return event


@pytest.fixture
def exchange(tmp_path: Path) -> Exchange:
    found = Exchange(tmp_path)
    assert found.plan().objects == found.plan().conflicts == ()
    found.edit(EDIT)
    return found


def _empty(plan: ExportPlan) -> bool:
    return plan.objects == () and plan.conflicts == ()


def test_an_accepted_edit_stays_and_is_not_opened_again(exchange: Exchange) -> None:
    exchange.decide(exchange.conflict(), "accept")
    assert _empty(exchange.plan())
    exchange.apply(exchange.plan())
    assert exchange.opened == [] and exchange.counterpart == EDIT


def test_a_rejected_edit_is_replaced_only_by_the_next_applied_plan(exchange: Exchange) -> None:
    event = exchange.decide(exchange.conflict(), "reject")
    assert exchange.counterpart == EDIT, "a decision writes nothing"
    plan = exchange.plan()
    assert plan.conflicts == ()
    (change,) = plan.objects[0].fields
    assert (change.before, change.after, change.decision) == (EDIT, KN, event.decision_id)
    assert exchange.counterpart == EDIT, "a plan writes nothing"
    save_plan(exchange.data, plan)
    assert load_plan(exchange.data, plan.plan_id) == plan
    result = exchange.apply(plan)
    assert [item.outcome for item in result.receipts] == ["read_back_equal"]
    assert exchange.counterpart == KN and _empty(exchange.plan())
    sent = list(exchange.writer.writes)
    assert exchange.apply(plan).skipped == 1
    assert exchange.writer.writes == sent


@pytest.mark.parametrize("decided", ["before", "after"])
@pytest.mark.parametrize("outcome", ["accept", "reject"])
def test_a_merge_keeps_the_question_and_its_decision(
    exchange: Exchange, outcome: str, decided: str
) -> None:
    item = exchange.conflict()
    if decided == "before":
        exchange.decide(item, outcome)
        exchange.merge()
    else:
        exchange.merge()
        assert exchange.conflict() == item, "nobody is asked about the same values twice"
        exchange.decide(item, outcome)
    plan = exchange.plan()
    assert plan.conflicts == ()
    changes = [(change.kn_id, field.after) for change in plan.objects for field in change.fields]
    assert changes == ([] if outcome == "accept" else [(kn("b4"), KN)])


@pytest.mark.parametrize("outcome", ["accept", "reject"])
@pytest.mark.parametrize("side", ["kn", "counterpart"])
def test_a_changed_value_opens_a_new_item(exchange: Exchange, outcome: str, side: str) -> None:
    first = exchange.conflict()
    exchange.decide(first, outcome)
    if side == "kn":
        exchange.kn = "KN Renamed"
    else:
        exchange.edit("Second Edit")
    assert exchange.conflict().key != first.key


def test_the_same_edit_after_a_later_write_is_another_question(exchange: Exchange) -> None:
    first = exchange.conflict()
    exchange.decide(first, "reject")
    exchange.apply(exchange.plan())
    exchange.edit(EDIT)
    second = exchange.conflict()
    assert second.key != first.key
    exchange.decide(second, "reject")
    result = exchange.apply(exchange.plan())
    assert len(result.receipts) == 1 and exchange.counterpart == KN
    assert [value for *_, value in exchange.writer.writes] == [value_text(KN)] * 3


def test_a_kn_value_that_returns_is_sent_each_time(tmp_path: Path) -> None:
    exchange = Exchange(tmp_path)
    for value in ("KN Renamed", KN, "KN Renamed"):
        exchange.kn = value
        assert len(exchange.apply(exchange.plan()).receipts) == 1
        assert exchange.counterpart == value


def test_a_revoked_or_disputed_decision_opens_the_conflict_again(exchange: Exchange) -> None:
    item = exchange.conflict()
    accepted = exchange.decide(item, "accept")
    revoked = exchange.decide(item, "revoke", accepted)
    assert exchange.conflict() == item
    # A replaced decision counts, and the replaced one does not.
    rejected = exchange.decide(item, "reject", revoked)
    assert exchange.plan().objects[0].fields[0].decision == rejected.decision_id
    # Two decisions that do not know of each other decide nothing.
    exchange.decide(item, "accept", revoked)
    assert exchange.conflict() == item


def test_a_stopped_write_after_a_rejection_resumes_and_is_sent_once(exchange: Exchange) -> None:
    exchange.decide(exchange.conflict(), "reject")
    plan = exchange.plan()
    read, sent = exchange.writer.read, len(exchange.writer.writes)

    def lost(*_: object) -> str:
        raise ConnectionError("the reply was lost")

    exchange.writer.read = lost
    with pytest.raises(ConnectionError):
        exchange.apply(plan)
    exchange.writer.read = read
    result = exchange.apply(plan)
    assert [item.outcome for item in result.receipts] == ["read_back_equal"]
    assert len(exchange.writer.writes) == sent + 1


def test_a_rejection_holds_when_its_write_stopped_before_it_was_sent(exchange: Exchange) -> None:
    event = exchange.decide(exchange.conflict(), "reject")
    plan, write = exchange.plan(), exchange.writer.write

    def refused(*_: object) -> None:
        raise ConnectionError("not sent")

    exchange.writer.write = refused
    with pytest.raises(ConnectionError):
        exchange.apply(plan)
    exchange.writer.write = write
    (receipt,) = exchange.apply(plan).receipts
    assert (receipt.outcome, exchange.counterpart) == ("read_back_differs", EDIT)
    again = exchange.plan()
    assert again.conflicts == () and again.objects[0].fields[0].decision == event.decision_id
    exchange.apply(again)
    assert exchange.counterpart == KN and _empty(exchange.plan())


def test_a_decision_about_another_instance_does_not_count(exchange: Exchange) -> None:
    exchange.decide(exchange.conflict(), "reject")
    (conflict,) = _undecided(exchange)
    history = FieldHistory.of(_session(exchange.data).rows(), exchange.decisions)
    assert history.verdict(conflict, INSTANCE) is not None
    assert history.verdict(conflict, "another-instance") is None


def _undecided(exchange: Exchange):
    decisions, exchange.decisions = exchange.decisions, []
    conflicts = exchange.plan().conflicts
    exchange.decisions = decisions
    return conflicts


def _both_kinds(item: ReviewItem) -> tuple[ReviewItem, ReviewItem]:
    """One question can stand in two items, because a candidate does not name the review kind."""
    kinds = ("fact_conflict", "owner_override")
    first, second = (item.model_copy(update={"kind": kind}) for kind in kinds)
    assert first.key != second.key and first.candidates == second.candidates
    return first, second


def test_decisions_recorded_together_keep_the_kn_value_whatever_their_keys(
    exchange: Exchange,
) -> None:
    tied, edited = _both_kinds(exchange.conflict())
    orders = set()
    for _ in range(12):
        accepted = exchange.decide(tied, "accept")
        exchange.at -= timedelta(hours=1)
        rejected = exchange.decide(edited, "reject")
        assert accepted.recorded_at == rejected.recorded_at
        orders.add(accepted.decision_id < rejected.decision_id)
        for events in ((accepted, rejected), (rejected, accepted)):
            (verdict,) = verdicts(events).values()
            assert (verdict.decision_id, verdict.accepted) == (rejected.decision_id, False)
    assert orders == {True, False}


def test_a_revoked_decision_leaves_the_one_about_the_other_item(exchange: Exchange) -> None:
    tied, edited = _both_kinds(exchange.conflict())
    kept = exchange.decide(tied, "accept")
    dropped = exchange.decide(edited, "accept")
    revoked = exchange.decide(edited, "revoke", dropped)
    (verdict,) = verdicts((kept, dropped, revoked)).values()
    assert (verdict.decision_id, verdict.accepted) == (kept.decision_id, True)
