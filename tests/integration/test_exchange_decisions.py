"""An exchange conflict that an InvenTree apply records is decided in the queue and rebuilt."""

import json
import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn import cli
from kn.db.rebuild import rebuild
from kn.evidence.reviews import ReviewItem
from kn.evidence.store import evidence_tables, record
from kn.identity.journal import Journal as IdentityJournal
from kn.interchange.inventree.export import prepare as export
from kn.interchange.inventree.export.current import read_known
from kn.interchange.inventree.export.model import OWNER_EDIT, TIED_RANK, ExportPlan
from kn.interchange.inventree.export.review import Verdict, verdicts
from kn.interchange.ledger.contract import ledger_contract
from kn.interchange.sync.model import JOURNAL_NAME
from kn.review import operator
from kn.review.fact_scope import applied
from kn.review.model import Decision
from kn.review.queue import Item, items
from kn.review.queue_store import submit
from tests.evidence.selection_fixtures import MAKER, T0, stated
from tests.identity.test_identity_operator import Session as Terminal
from tests.integration.test_evidence import _check_references
from tests.integration.test_model_baseline import _drain_references
from tests.integration.test_review_operator import Engine
from tests.integration.test_review_queue import ACTOR, prepare, request
from tests.interchange.inventree.test_write_export import (
    INSTANCE,
    SOURCE,
    Memory,
    _apply,
    _edited_company,
)
from tests.interchange.ledger_fixture import kn

KINDS = {OWNER_EDIT: "owner_override", TIED_RANK: "fact_conflict"}
STATES = {"accept": "accepted", "reject": "rejected"}

type Decide = Callable[..., Decision]


def _conflicting(*reasons: str) -> ExportPlan:
    """A plan with one edited company for each reason."""
    plan = _edited_company()
    (conflict,) = plan.conflicts
    return replace(
        plan,
        conflicts=tuple(
            replace(conflict, reason=reason, kn_id=kn(f"b{number}"), counterpart_key=str(number))
            for number, reason in enumerate(reasons, start=1)
        ),
    )


def _applied(connection: Connection, data: Path, plan: ExportPlan) -> None:
    _apply(data, plan, Memory(), lambda found: record(connection, found))


def _only(connection: Connection, resolver, data: Path) -> Item:
    (item,) = items(connection, resolver, IdentityJournal(data)).values()
    return item


def _documents(connection: Connection, resolver, data: Path) -> dict[str, dict[str, object]]:
    found = items(connection, resolver, IdentityJournal(data))
    return {key: item.document(applied(connection)) for key, item in found.items()}


@pytest.fixture
def decide(rebuild_connection: Connection, tmp_path: Path) -> Decide:
    resolver, _ = prepare(rebuild_connection, tmp_path)

    def run(item: Item, outcome: str, at: datetime = T0 + timedelta(days=365), **extra) -> Decision:
        selected = extra.pop("selected", item.candidates[0])
        review = request(
            item, selected, outcome=outcome, name=f"{outcome}-{item.item_id}", at=at, **extra
        )
        return submit(
            rebuild_connection, tmp_path, "fixture", resolver, review, lambda: ACTOR, lambda: at
        )

    run.resolver = resolver
    return run


def test_decisions_leave_the_open_queue_and_survive_two_rebuilds(
    rebuild_connection: Connection, tmp_path: Path, decide: Decide
) -> None:
    connection, resolver = rebuild_connection, decide.resolver
    cases = [(reason, outcome) for reason in KINDS for outcome in STATES]
    _applied(connection, tmp_path, _conflicting(*(reason for reason, _ in cases)))
    opened = _documents(connection, resolver, tmp_path)
    assert {row["state"] for row in opened.values()} == {"open"} and len(opened) == len(cases)
    chosen = {}
    for item in items(connection, resolver, IdentityJournal(tmp_path)).values():
        reason, outcome = cases[int(item.details["exchange"][0]["counterpart_key"]) - 1]
        assert item.kind == KINDS[reason]
        chosen[item.item_id] = (outcome, decide(item, outcome).decision_id)
    decided = _documents(connection, resolver, tmp_path)
    assert {key: (row["state"], row["heads"]) for key, row in decided.items()} == {
        key: (STATES[outcome], [event]) for key, (outcome, event) in chosen.items()
    }
    table = evidence_tables()["review_decisions"]
    query = sa.select(table).order_by(table.c.decision_id)
    stored = connection.execute(query).mappings().all()
    assert {row["item_id"]: (row["outcome"], row["selected_claim_key"]) for row in stored} == {
        key: (outcome, None) for key, (outcome, _) in chosen.items()
    }
    for _ in range(2):
        _check_references(connection, evidence_tables())
        _drain_references(connection, ledger_contract())
        report = rebuild(connection, data_dir=tmp_path)
        assert {entry.decision_id: entry.state for entry in report} == {
            event: "applied" for _, event in chosen.values()
        }
        assert _documents(connection, resolver, tmp_path) == decided
        assert connection.execute(query).mappings().all() == stored


def test_the_review_command_decides_a_conflict_and_the_next_plan_reads_it(
    rebuild_connection: Connection, tmp_path: Path, decide: Decide, monkeypatch, caplog
) -> None:
    connection = rebuild_connection
    for module in (operator, export):
        monkeypatch.setattr(module, "engine_from_env", lambda role="reader": Engine(connection))
    monkeypatch.setattr(operator, "read_transaction", Engine.begin)
    _applied(connection, tmp_path, _edited_company())
    with caplog.at_level(logging.INFO):
        assert cli.main(["review", "list", "--overrides", "--json"]) == 0
        (listed,) = json.loads(caplog.records[-1].message)["items"]
        (candidate,) = listed["candidates"]
        session = Terminal("yes")
        monkeypatch.setattr(operator, "TTY", session)
        words = ["review", "decide", "--domain", "fixture", "--item", listed["item_id"], "--json"]
        words += ["--select", candidate, "--outcome", "reject", "--request-id", "exchange-1"]
        words += ["--performed-at", "2026-07-01T12:00:00Z", "--reason", "Typing error"]
        assert cli.main([*words, "--evidence", "review:fixture"]) == 0
        event = json.loads(caplog.records[-1].message)["decision"]
    assert "Owner Edit" in session.output.message and "KN Export" in session.output.message
    known = read_known(Engine(connection), tmp_path, INSTANCE, "internal", SOURCE)
    assert verdicts(known.decisions) == {candidate: Verdict(event["decision_id"], accepted=False)}


def test_an_item_shows_both_values_and_what_each_outcome_selects(
    rebuild_connection: Connection, tmp_path: Path, decide: Decide
) -> None:
    _applied(rebuild_connection, tmp_path, _edited_company())
    details = _only(rebuild_connection, decide.resolver, tmp_path).details
    assert details["claims"] == []
    (shown,) = details["exchange"]
    assert (shown["counterpart"], shown["resource"], shown["counterpart_key"]) == (
        INSTANCE,
        "company",
        "9",
    )
    assert (shown["kn_value"], shown["counterpart_value"]) == ("KN Export", "Owner Edit")
    assert shown["selects"] == {"accept": "counterpart_value", "reject": "kn_value"}


def test_an_item_without_its_claim_its_conflict_or_a_choice_is_refused(
    rebuild_connection: Connection, tmp_path: Path, decide: Decide
) -> None:
    connection, resolver = rebuild_connection, decide.resolver
    _applied(connection, tmp_path, _edited_company())
    item = _only(connection, resolver, tmp_path)
    with pytest.raises(ValueError, match="explicit"):
        decide(item, "accept", selected=None)
    journal = tmp_path / "exchange" / INSTANCE / JOURNAL_NAME
    kept = journal.read_bytes()
    journal.unlink()
    with pytest.raises(ValueError, match="orphaned"):
        decide(item, "accept")
    journal.write_bytes(kept)
    # The same candidate beside a claim that no table holds.
    absent = ReviewItem(
        kind="fact_conflict",
        kn_id=item.details["kn_id"],
        field_id=item.details["field_id"],
        fact_key=connection.scalar(sa.select(evidence_tables()["review_items"].c.fact_key)),
        candidates=(*item.candidates, stated(MAKER, "1250").key),
        reason_code="equal_rank_disagreement",
        opened_by="engine:fixture",
        opened_at=T0,
    )
    record(connection, [absent])
    mixed = items(connection, resolver, IdentityJournal(tmp_path))[absent.key]
    with pytest.raises(ValueError, match="orphaned"):
        decide(mixed, "accept", selected=item.candidates[0])
    assert applied(connection) == ()
