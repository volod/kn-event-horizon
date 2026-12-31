"""What a withdrawal does to the review items that name its claims, at once and after a rebuild."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts.registry import registered_contracts
from kn.evidence.store import evidence_tables
from kn.identity.journal import Journal
from kn.review.fact_scope import applied
from kn.review.facts import refresh
from kn.review.model import Decision, Request
from kn.review.queue import EVIDENCE, Item, items
from kn.review.queue_store import submit
from kn.review.targets import ContractResolver
from tests.integration.stated_source import ready_source
from tests.integration.test_review_queue import ACTOR, request
from tests.integration.withdrawal_cases import WITHDRAWN_AT, Pages

REVIEWED = datetime(2026, 3, 1, tzinfo=UTC)


@pytest.fixture
def pages(seeded_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Pages:
    return Pages(ready_source(seeded_connection, monkeypatch, tmp_path))


def _conflict(pages: Pages) -> dict[str, str]:
    """Two records state different quantities on one day. The claims by record key."""
    pages.load(1, 10, "a")
    pages.load(1, 20, "b")
    claims = evidence_tables()["claims"]
    found = {
        row["archive"]: row["claim_key"]
        for row in pages.connection.execute(
            sa.select(claims.c.claim_key, claims.c.fetch_id.label("archive")).where(
                claims.c.field_id == "stock.quantity"
            )
        ).mappings()
    }
    return {key: found[pages.captures[1, key]] for key in ("a", "b")}


def _item(pages: Pages) -> Item:
    resolver = ContractResolver.registered(registered_contracts())
    found = items(pages.connection, resolver, Journal(pages.source.data)).values()
    (item,) = (value for value in found if value.kind == "fact_conflict")
    return item


def _decide(
    pages: Pages, selected: str, name: str = "first", at: datetime = REVIEWED, **changes: object
) -> Decision:
    resolver = ContractResolver.registered(registered_contracts())
    review = request(_item(pages), selected, name=name, at=at, **changes)
    decision = submit(
        pages.connection,
        pages.source.data,
        "fixture",
        resolver,
        review,
        lambda: ACTOR,
        lambda: review.performed_at,
    )
    refresh(pages.connection, Journal(pages.source.data), registered_contracts())
    return decision


def test_an_open_item_leaves_the_queue_with_its_candidate(pages: Pages) -> None:
    _conflict(pages)
    assert _item(pages).kind == "fact_conflict"
    pages.withdraw((1, "b"))
    assert pages.reviews()["items"] == [] and pages.quantities() == ["10"]
    pages.rebuilds_agree()


@pytest.mark.parametrize(("gone", "current"), [("b", "10"), ("a", "20")])
def test_an_answered_item_keeps_its_decision_and_names_the_withdrawn_candidate(
    pages: Pages, gone: str, current: str
) -> None:
    keys = _conflict(pages)
    _decide(pages, keys["a"])
    pages.withdraw((1, gone))
    assert pages.quantities() == [current]
    (shown,) = pages.reviews()["items"]
    assert shown["state"] != "open" and sorted(shown["candidates"]) == sorted(keys.values())
    assert [row["claim_key"] for row in shown["details"]["withdrawn"]] == [keys[gone]]
    assert [row["claim_key"] for row in shown["details"]["claims"]] == [
        key for name, key in keys.items() if name != gone
    ]
    assert pages.reviews()["orphans"] == []
    pages.rebuilds_agree()


def test_a_withdrawn_candidate_cannot_be_accepted(pages: Pages) -> None:
    keys = _conflict(pages)
    first = _decide(pages, keys["a"])
    pages.withdraw((1, "b"))
    named = {"predecessors": (first.decision_id,)}
    with pytest.raises(ValueError, match="withdrawn"):
        _decide(pages, keys["b"], "second", outcome="supersede", **named)
    _decide(pages, keys["a"], "third", WITHDRAWN_AT + timedelta(days=1), outcome="revoke", **named)
    assert pages.quantities() == ["10"]
    pages.rebuilds_agree()


def test_decisions_about_withdrawn_rows_end_with_them(pages: Pages) -> None:
    """A person can review a claim or its evidence without the queue."""
    keys = _conflict(pages)
    resolver = ContractResolver.registered(registered_contracts())
    tables = evidence_tables()
    kept = set()
    for page, key in keys.items():
        found = dict(_row(pages, tables["claims"].c.claim_key, key))
        for name, column in (("claims", "claim_key"), ("evidence_records", "evidence_id")):
            row = _row(pages, tables[name].c[column], found[column])
            target = resolver.dataset(EVIDENCE, name).target(dict(row), "factual")
            review = Request(
                request_id=f"{page}-{name}",
                target=target,
                outcome="accept",
                performed_at=REVIEWED,
                reason="Compared the page",
                evidence="review:fixture",
            )
            decision = submit(
                pages.connection,
                pages.source.data,
                "fixture",
                resolver,
                review,
                lambda: ACTOR,
                lambda: REVIEWED,
            )
            if page == "a":
                kept.add(decision.decision_id)
    pages.withdraw((1, "b"))
    assert {event.decision_id for event in applied(pages.connection)} == kept
    assert len(pages.reviews()["orphans"]) == 2
    pages.rebuilds_agree()


def _row(pages: Pages, column: sa.Column[str], key: str) -> sa.RowMapping:
    query = sa.select(column.table).where(column == key)
    return pages.connection.execute(query).mappings().one()
