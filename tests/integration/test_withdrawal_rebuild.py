"""A withdrawal has one effect: at once, and after every rebuild."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.evidence.asof import claims_as_of
from kn.evidence.lineage import SqlEvidenceRows
from kn.evidence.ranking import Audience
from kn.evidence.records import Time
from kn.evidence.store import evidence_tables
from kn.evidence.values import TextValue
from kn.identity.journal import Journal
from kn.identity.lineage import lineage
from kn.identity.model import SourceKey
from kn.identity.tracking.delivery import Delivery, SetItem, SetStatement
from tests.integration.stated_source import SOURCE, object_record, ready_source
from tests.integration.withdrawal_cases import WITHDRAWN_AT, Pages
from tests.interchange.builders import OFFER, PART

STARTS = datetime(2026, 4, 1, tzinfo=UTC)
HELD = {"warehouse": "a"}


@pytest.fixture
def pages(seeded_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Pages:
    return Pages(ready_source(seeded_connection, monkeypatch, tmp_path))


def _run(pages: Pages, steps: str) -> None:
    """`1=10` loads the page of day 1 with 10, `3=` one that leaves it empty, `-1,3` withdraws two."""
    for step in steps.split():
        if step.startswith("-"):
            pages.withdraw(*((int(number), "") for number in step[1:].split(",")))
            continue
        number, _, value = step.partition("=")
        pages.load(int(number), int(value) if value else None)


@pytest.mark.parametrize(
    ("steps", "current"),
    [
        pytest.param("1=10 2=20 -1", "20", id="first"),
        pytest.param("1=10 2=20 3=30 -2", "30", id="middle"),
        pytest.param("1=10 2=20 -2", None, id="last"),
        pytest.param("1=10 2=20 3=10 -3", None, id="last-of-a-returned-value"),
        pytest.param("1=10 2=20 -2 3=30", "30", id="corrected-again"),
        pytest.param("1=10 2= -2", None, id="empty"),
        pytest.param("3= -3 1=10", None, id="empty-before-its-late-value"),
        pytest.param("3= 1=10 -3", None, id="empty-after-its-late-value"),
        pytest.param("1=10 2=20 3= -2", None, id="value-before-an-empty-one"),
        pytest.param("1=10 3= 2=20 -2", None, id="late-value-before-an-empty-one"),
        pytest.param("1=10 2=20 3=30 -1,2", "30", id="all-but-the-last"),
        pytest.param("1=10 2=20 3=30 -2,3", None, id="all-but-the-first"),
        pytest.param("1=10 3=10 -3", "10", id="repeat"),
        pytest.param("1=10 3=10 -3 2=20", "10", id="repeat-before-a-late-value"),
        pytest.param("1=10 3=10 2=20 -3", None, id="repeat-after-a-late-value"),
        pytest.param("1=10 3=10 -1,3 2=20", None, id="both-sides-before-a-late-value"),
        pytest.param("1=10 3=10 2=20 -1,3", None, id="both-sides-after-a-late-value"),
        pytest.param("1=10 3=30 2=20 -2", "30", id="late-value"),
    ],
)
def test_a_withdrawal_has_one_effect(pages: Pages, steps: str, current: str | None) -> None:
    _run(pages, steps)
    shown = [] if current is None else [current]
    assert [value for value in pages.quantities() if value is not None] == shown
    assert [value for value in pages.exported() if value != "source_empty"] == [
        int(value) for value in shown
    ]
    pages.rebuilds_agree()


@pytest.mark.parametrize(
    ("steps", "current"),
    [
        pytest.param("1=10 3=10 -1", "10", id="kept"),
        pytest.param("1=10 -1 3=10", "10", id="again"),
        pytest.param("1=10 -1 3=10 4=10", "10", id="again-twice"),
        pytest.param("1=10 -1 3=10 -3 4=10", "10", id="again-after-each"),
        pytest.param("1=10 3=10 4=10 -1,3", "10", id="last-of-three"),
        pytest.param("1=10 3=10 4=10 -1 -3", "10", id="last-of-three-in-turn"),
        pytest.param("1=10 3=10 4=10 -1 -4 -3", None, id="none-left"),
        pytest.param("1=10 3=10 -1 2=20", "10", id="before-a-late-value"),
        pytest.param("1=10 3=10 2=20 -1", "10", id="after-a-late-value"),
        pytest.param("1=10 3=10 2=20 4=30 -1", "30", id="late-value-and-a-change"),
        pytest.param("1=10 3=10 2=20 4=30 -1,4", None, id="change-gone"),
        pytest.param("1=10 3=10 4=10 5=10 2=20 -3,5", "10", id="middle-repeat-after-a-late-value"),
        pytest.param("1=10 3=10 5=10 4=10 2=20 -3 -2", "10", id="late-repeat-and-late-value"),
        pytest.param("1=10 2=20 3=10 -3 4=10", "10", id="returned-value"),
        pytest.param("1=10 2=20 3=20 -2", "20", id="changed-value"),
        pytest.param("1=10 2=20 3=20 -2 4=30", "30", id="changed-value-and-a-change"),
        pytest.param("1=10 2= 3= -2", "10", id="empty-in-review"),
        pytest.param("1=10 3= 4= 2=20 -3", "20", id="empty-in-review-after-a-late-value"),
    ],
)
def test_a_value_stays_while_a_capture_of_it_is_kept(
    pages: Pages, steps: str, current: str | None
) -> None:
    _run(pages, steps)
    shown = [] if current is None else [current]
    assert pages.quantities() == shown
    pages.rebuilds_agree()


def test_a_rebuild_before_a_late_value_changes_nothing(pages: Pages) -> None:
    _run(pages, "1=10 3=10 -1,3")
    pages.rebuilds_agree()
    _run(pages, "2=20")
    assert pages.quantities() == []
    pages.rebuilds_agree()


def test_another_record_wins_when_the_newest_repeat_is_withdrawn(pages: Pages) -> None:
    pages.load(1, 10, "a")
    pages.load(2, 20, "b")
    pages.load(3, 10, "a")
    assert pages.quantities() == ["10"]
    pages.withdraw((3, "a"))
    assert pages.quantities() == ["20"]
    pages.rebuilds_agree()


def test_an_empty_statement_still_holds_the_late_value_before_it(pages: Pages) -> None:
    """It names the withdrawn value, but the late one stands between them."""
    _run(pages, "1=10 3= 2=20")
    assert pages.quantities() == ["20"] and len(pages.reviews()["items"]) == 1
    _run(pages, "-1")
    assert pages.quantities() == ["20"] and len(pages.reviews()["items"]) == 1
    pages.rebuilds_agree()


@pytest.mark.parametrize(("gone", "before", "after"), [(3, ["20"], []), (2, [], ["30"])])
def test_a_scheduled_change_and_a_late_value_before_it(
    pages: Pages, gone: int, before: list[str], after: list[str]
) -> None:
    pages.load(1, 10)
    pages.load(3, 30, starts=STARTS)
    pages.load(2, 20)
    pages.withdraw((gone, ""))
    assert pages.quantities() == after
    for _ in range(2):
        assert _valid(pages, STARTS - timedelta(days=1)) == before
        assert _valid(pages, STARTS + timedelta(days=1)) == after
        pages.source.rebuild()
    pages.rebuilds_agree()


def _valid(pages: Pages, at: datetime) -> list[str]:
    """The quantities in force at a valid time."""
    query = claims_as_of(evidence_tables(), None, at)
    return [
        f"{row['value_number']:f}".split(".")[0]
        for row in pages.connection.execute(query).mappings()
        if row["field_id"] == "stock.quantity"
    ]


@pytest.mark.parametrize(
    ("gone", "kept"), [(1, {"5"}), (2, {"5"}), (3, {"5"})], ids=["first", "middle", "last"]
)
def test_a_withdrawn_set_member(pages: Pages, gone: int, kept: set[str]) -> None:
    """The second page adds a member, and the third one drops the first."""
    for number, values in ((1, ("3.3",)), (2, ("3.3", "5")), (3, ("5",))):
        pages.deliver(_parameter(pages, number, values))
    pages.withdraw((gone, "set"))
    facts, claims = evidence_tables()["canonical_facts"], evidence_tables()["claims"]
    query = sa.select(claims.c.value_text).where(
        claims.c.claim_key.in_(sa.select(facts.c.claim_key).where(facts.c.knowledge_to.is_(None))),
        claims.c.field_id == "parameter.raw_value",
    )
    assert set(pages.connection.scalars(query)) == kept
    pages.rebuilds_agree()


@pytest.mark.parametrize("order", [(1, 3, 4, 2), (1, 2, 3, 4), (3, 4, 1, 2), (4, 3, 2, 1)])
def test_a_repeated_member_stays_when_its_first_page_is_gone_and_a_late_page_lacks_it(
    pages: Pages, order: tuple[int, ...]
) -> None:
    """Page 3 repeats the member of page 1, page 4 schedules a change of it, and page 2 lacks it."""
    said: dict[int, tuple[str, ...]] = {1: ("5",), 2: (), 3: ("5",), 4: ("5",)}
    for number in order:
        starts = STARTS if number == 4 else None
        pages.deliver(_parameter(pages, number, said[number], starts))
    pages.withdraw((1, "set"))
    claims, evidence = evidence_tables()["claims"], evidence_tables()["evidence_records"]
    query = (
        sa.select(claims.c.value_text)
        .join(evidence, evidence.c.evidence_id == claims.c.evidence_id)
        .where(evidence.c.archive_record_id == pages.captures[3, "set"])
    )
    assert "5" in set(pages.connection.scalars(query))
    pages.rebuilds_agree()


def _parameter(
    pages: Pages, number: int, values: tuple[str, ...], starts: datetime | None = None
) -> Delivery:
    capture = pages.capture(number, "set")
    scheduled: dict[str, Any] = (
        {}
        if starts is None
        else {"revision_kind": "scheduled", "valid_from": Time(at=starts, precision="second")}
    )
    members = tuple(
        SetItem(value=TextValue(text=value, language="und"), locator="/data", **scheduled)
        for value in values
    )
    return Delivery(
        record=SourceKey(source=SOURCE, key="fixture-parameter"),
        parent=object_record(PART),
        ordering="fetch",
        fetch_id=capture,
        archive_record_id=capture,
        fetched_at=datetime(2026, 2, number, tzinfo=UTC),
        origin_uri="https://example.invalid/parameter/1",
        locator_kind="json_pointer",
        rights="CC0-1.0",
        code_digest="0" * 64,
        contract_digest="0" * 64,
        assertion_type="declared",
        evidence_class="primary",
        sets=(SetStatement(field_id="parameter.raw_value", locator="/data", items=members),),
    )


def test_lineage_names_a_withdrawn_claim_without_its_content(pages: Pages) -> None:
    _run(pages, "1=10 2=7654321")
    (shown,) = [row for row in pages.lineage()["claims"] if row["value_number"] == "7654321"]
    assert pages.lineage()["withdrawn"] == []
    pages.withdraw((2, ""))
    view = pages.lineage()
    assert view["withdrawn"] == [
        {
            "claim_key": shown["claim_key"],
            "kn_id": OFFER,
            "field_id": "stock.quantity",
            "record_id": shown["record_id"],
            "source_version_id": shown["source_version_id"],
            "archive_record_id": pages.captures[2, ""],
            "recorded_at": "2026-02-02T00:00:00Z",
            "withdrawn_at": WITHDRAWN_AT.isoformat().replace("+00:00", "Z"),
        }
    ]
    assert "7654321" not in str({**view, "records": None})
    assert shown["evidence_id"] not in str(view)
    state = Journal(pages.source.data).state()
    limited = Audience(name="public", rights=frozenset({"CC0-1.0"}))
    narrow = lineage(state, SqlEvidenceRows(pages.connection), OFFER, audience=limited)
    assert narrow["withdrawn"] == [] and narrow["withheld"]["withdrawn"] == 1


def test_an_empty_statement_whose_conditions_went_with_its_value_changes_no_other_fact(
    pages: Pages,
) -> None:
    """The statement names no conditions, and the quantity without conditions has a value."""
    pages.load(1, 3, "plain")
    pages.load(2, 40, conditions=HELD)
    pages.load(3, None, conditions=HELD, bare=True)
    pages.withdraw((2, ""))
    assert pages.quantities() == ["3"]
    pages.rebuilds_agree()


def test_an_interrupted_sweep_is_completed_by_the_next_one(pages: Pages) -> None:
    """The page made no claim, so only its evidence tells that the database still counts it."""
    pages.load(1, 10, "a")
    pages.load(2, 20, "b")
    pages.load(3, 10, "a")
    pages.interrupt((3, "a"))
    assert pages.quantities() == ["10"]
    pages.sweep()
    assert pages.quantities() == ["20"]
    live = pages.state()
    assert pages.sweep()["claims_updated"] == 0 and pages.state() == live
    pages.rebuilds_agree()
