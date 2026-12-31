"""Claims that arrive after later or simultaneous ones replace only the versions they explain."""

from datetime import timedelta
from itertools import permutations, product
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.evidence.fact_store import write
from kn.evidence.facts import SelectionOutcome
from kn.evidence.model import Claim
from kn.evidence.projection import Version, history
from kn.evidence.read import related_claims
from kn.evidence.selection import Subject
from kn.evidence.store import evidence_tables, record
from kn.evidence.values import Missing
from kn.identity.journal import Journal
from kn.identity.model import Merge, SourceKey
from kn.identity.tracking.delivery import Statement
from kn.interchange.export.claim_read import _claims, _stated_conditions
from kn.review.facts import Arrived, refresh
from kn.review.model import digest
from tests.evidence.selection_fixtures import (
    AGGREGATOR,
    CONTEXT,
    MAKER,
    MAKER_TWO,
    MASS,
    OWNER,
    T0,
    kg,
    policy,
    stated,
)
from tests.identity.tracking_fixtures import delivery, link
from tests.integration.stated_records import organization
from tests.integration.stated_source import CONTRACT, evidence_rows, ready_source
from tests.integration.test_identity_effects import TWIN, _change, _named
from tests.integration.test_identity_tracking import _track
from tests.integration.test_review_refresh import _contract
from tests.interchange.builders import ORG
from tests.sample_keys import archive_id

HOUR = timedelta(hours=1)

type Rows = dict[str, list[dict[str, object]]]


def _history(claims: list[Claim], **changes: object) -> list[Version]:
    return list(history(Subject.of(claims[0]), claims, policy(**changes), CONTEXT))


def _rows(connection: Connection) -> Rows:
    result: Rows = {}
    for name in ("canonical_facts", "selection_outcomes"):
        table = evidence_tables()[name]
        query = sa.select(table).order_by(*table.primary_key.columns)
        result[name] = [dict(row) for row in connection.execute(query).mappings()]
    return result


def test_a_late_claim_gives_the_history_of_an_ordered_load(
    seeded_connection: Connection, tmp_path: Path
) -> None:
    connection = seeded_connection
    late_claims = [
        (AGGREGATOR, "9"),
        (MAKER_TWO, "9"),
        (MAKER_TWO, "5"),
        (OWNER, "9"),
        (OWNER, "5"),
    ]
    for (source, value), gap in product(late_claims, (timedelta(0), HOUR)):
        case = connection.begin_nested()
        first, late = stated(MAKER, "5", at=T0 + gap), stated(source, value, at=T0)
        record(connection, [first, late])
        whole = _history([first, late])
        with connection.begin_nested() as ordered:
            write(connection, whole)
            expected = _rows(connection)
            ordered.rollback()
        write(connection, _history([first]))
        write(connection, whole, earlier=lambda first=first: _history([first]))
        assert _rows(connection) == expected, (source, value, gap)
        facts = expected["canonical_facts"]
        assert len({row["knowledge_from"] for row in facts}) == len(facts)
        assert [row["knowledge_to"] for row in facts].count(None) == 1
        case.rollback()


def test_a_late_claim_replaces_an_outcome_of_a_version_that_stays(
    seeded_connection: Connection, tmp_path: Path
) -> None:
    connection = seeded_connection
    known = [stated(MAKER, "5"), stated(AGGREGATOR, "9", at=T0 + HOUR)]
    late = stated(MAKER_TWO, "5", at=T0 + HOUR)
    record(connection, [*known, late])
    write(connection, _history(known))
    write(connection, _history([*known, late]), earlier=lambda: _history(known))
    whole = _history([*known, late])
    outcomes = {
        row.key for version in whole for row in version.records if isinstance(row, SelectionOutcome)
    }
    found = _rows(connection)
    assert {row["outcome_id"] for row in found["selection_outcomes"]} == outcomes
    assert {row["fact_version_id"] for row in found["canonical_facts"]} == {
        version.fact.key for version in whole
    }


def test_the_claim_that_a_late_one_precedes_is_read_with_it_and_replaces_it_in_an_export(
    seeded_connection: Connection,
) -> None:
    """A split can leave the scheduled claim with another object than the late one."""
    other = "kn:0190a5f0-0000-7000-8000-0000000000a2"
    scheduled = stated(MAKER, "9", revision_kind="scheduled", valid=T0, kn_id=other)
    late = stated(
        MAKER, "5", at=T0 + HOUR, precedes=scheduled.key, source_version_id=digest("late")
    )
    record(seeded_connection, [scheduled, late])
    tables = evidence_tables()
    related = related_claims(seeded_connection, tables, {late.kn_id}, {MASS})
    assert {item.key for item in related} == {late.key, scheduled.key}
    current = _claims(seeded_connection, frozenset({MASS}), frozenset({late.kn_id, other}))
    assert [item.key for item in current] == [scheduled.key]


def test_an_empty_claim_names_the_conditions_of_the_late_one_right_before_it(
    seeded_connection: Connection,
) -> None:
    first = stated(MAKER, "5", conditions={"temperature_c": 25})
    empty = stated(
        MAKER,
        Missing(reason="source_empty"),
        at=T0 + HOUR,
        change_kind="emptied",
        supersedes=first.key,
        source_version_id=digest("empty"),
    )
    late = stated(
        MAKER,
        "9",
        at=T0 + 2 * HOUR,
        conditions={"temperature_c": 85},
        change_kind="changed",
        supersedes=first.key,
        precedes=empty.key,
        source_version_id=digest("late"),
    )
    record(seeded_connection, [first, empty])
    assert _stated_conditions(seeded_connection, [empty]) == {empty.key: {"temperature_c": 25}}
    record(seeded_connection, [late])
    assert _stated_conditions(seeded_connection, [empty]) == {empty.key: {"temperature_c": 85}}


def test_a_version_that_the_claims_do_not_explain_is_refused(
    seeded_connection: Connection, tmp_path: Path
) -> None:
    connection = seeded_connection
    first, second = stated(MAKER, "5"), stated(MAKER_TWO, "9")
    record(connection, [first, second])
    write(connection, _history([first], valueTolerance=1))
    stored = _rows(connection)
    for earlier in (None, lambda: _history([first])):
        with pytest.raises(ValueError, match="stored fact versions differ"):
            write(connection, _history([first, second]), earlier=earlier)
        assert _rows(connection) == stored


def test_an_unchanged_history_is_not_replayed_twice(
    seeded_connection: Connection, tmp_path: Path
) -> None:
    connection = seeded_connection
    first, later = stated(MAKER, "5"), stated(MAKER_TWO, "5", at=T0 + HOUR)
    record(connection, [first, later])
    write(connection, _history([first]))

    def unused() -> list[Version]:
        raise AssertionError("the stored rows are all in the new history")

    write(connection, _history([first, later]), earlier=unused)


def test_a_value_moved_to_other_conditions_at_one_instant_leaves_no_old_fact(
    seeded_connection: Connection, tmp_path: Path
) -> None:
    connection = seeded_connection
    identity = Journal(tmp_path)
    source = SourceKey(source=MAKER, key="1")
    link(identity, source)
    for number, conditions in enumerate(({"temperature_c": 25}, {"temperature_c": 85})):
        statement = Statement(
            field_id=MASS,
            value=kg("5"),
            original_value="5",
            conditions=conditions,
            locator="/mass",
        )
        item = delivery(statement, fetch=1, record=source, fetch_id=archive_id(f"fetch-{number}"))
        receipt = _track(connection, identity, item)
        added = frozenset(row.key for row in receipt.rows if isinstance(row, Claim))
        refresh(connection, identity, (_contract(),), arrived=Arrived(added))
    (fact,) = _rows(connection)["canonical_facts"]
    assert (fact["conditions_json"], fact["knowledge_to"]) == ('{"temperature_c":85}', None)


@pytest.mark.parametrize("order", tuple(permutations(range(3))))
def test_every_order_of_an_emptied_record_gives_one_fact_for_the_survivor_and_a_rebuild(
    seeded_connection: Connection,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    order: tuple[int, ...],
) -> None:
    """A record states a name, then another one, then none. Its object is merged in between."""
    source = ready_source(seeded_connection, monkeypatch, tmp_path, complete=False)
    names = [
        _named(TWIN, name, f"2026-03-0{day}T00:00:00Z") for day, name in enumerate(("A", "B"), 1)
    ]
    emptied = _named(TWIN, "", "2026-03-03T00:00:00Z")
    del emptied["fields"][0]["value"]
    emptied["fields"][0] |= {"change": "emptied", "missing_reason": "source_empty"}
    versions = [*names, emptied]
    source.load({**organization(CONTRACT), "kn_id": ORG, "fields": []})
    for index in order[:2]:
        source.load(versions[index])
    _change(source, Merge(kn_id=TWIN, survivor=ORG))
    source.load(versions[order[2]])
    assert source.deliver(source.deliveries[-1]) == 0, "a repeated delivery adds nothing"
    source.deliveries.pop()

    stored = evidence_rows(source.connection)
    claims = {row["claim_key"]: row for row in stored["claims"]}
    replaced = {row["supersedes"] for row in claims.values()}
    replaced |= {key for key, row in claims.items() if row["precedes"]}
    (current,) = (row for key, row in claims.items() if key not in replaced)
    (fact,) = (row for row in stored["canonical_facts"] if row["knowledge_to"] is None)
    assert current["missing_reason"] == "source_empty"
    assert (fact["kn_id"], claims[fact["claim_key"]]["value_text"]) == (ORG, "B")
    (item,) = (row for row in stored["review_items"] if row["item_id"] == fact["review_item_id"])
    assert item["kind"] == "empty_claim" and current["claim_key"] in item["candidates_json"]
    source.rebuilds_give(stored, times=2)
