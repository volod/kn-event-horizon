"""Claims that arrive after later or simultaneous ones replace only the versions they explain."""

from datetime import timedelta
from itertools import product
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.db.rebuild import rebuild
from kn.evidence.fact_store import write
from kn.evidence.facts import SelectionOutcome
from kn.evidence.model import Claim
from kn.evidence.projection import Version, history
from kn.evidence.selection import Subject
from kn.evidence.store import evidence_tables, record
from kn.identity.journal import Journal
from kn.identity.model import SourceKey
from kn.identity.tracking.delivery import Statement
from kn.review.facts import refresh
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
from tests.integration.test_identity_tracking import _track
from tests.integration.test_review_refresh import _contract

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
    rebuild_connection: Connection, tmp_path: Path
) -> None:
    connection = rebuild_connection
    rebuild(connection, data_dir=tmp_path)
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
    rebuild_connection: Connection, tmp_path: Path
) -> None:
    connection = rebuild_connection
    rebuild(connection, data_dir=tmp_path)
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


def test_a_version_that_the_claims_do_not_explain_is_refused(
    rebuild_connection: Connection, tmp_path: Path
) -> None:
    connection = rebuild_connection
    rebuild(connection, data_dir=tmp_path)
    first, second = stated(MAKER, "5"), stated(MAKER_TWO, "9")
    record(connection, [first, second])
    write(connection, _history([first], valueTolerance=1))
    stored = _rows(connection)
    for earlier in (None, lambda: _history([first])):
        with pytest.raises(ValueError, match="stored fact versions differ"):
            write(connection, _history([first, second]), earlier=earlier)
        assert _rows(connection) == stored


def test_an_unchanged_history_is_not_replayed_twice(
    rebuild_connection: Connection, tmp_path: Path
) -> None:
    connection = rebuild_connection
    rebuild(connection, data_dir=tmp_path)
    first, later = stated(MAKER, "5"), stated(MAKER_TWO, "5", at=T0 + HOUR)
    record(connection, [first, later])
    write(connection, _history([first]))

    def unused() -> list[Version]:
        raise AssertionError("the stored rows are all in the new history")

    write(connection, _history([first, later]), earlier=unused)


def test_a_value_moved_to_other_conditions_at_one_instant_leaves_no_old_fact(
    rebuild_connection: Connection, tmp_path: Path
) -> None:
    connection = rebuild_connection
    rebuild(connection, data_dir=tmp_path)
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
        item = delivery(statement, fetch=1, record=source, fetch_id=f"fetch-{number}")
        receipt = _track(connection, identity, item)
        arrived = {row.key for row in receipt.rows if isinstance(row, Claim)}
        refresh(connection, identity, (_contract(),), arrived=arrived)
    (fact,) = _rows(connection)["canonical_facts"]
    assert (fact["conditions_json"], fact["knowledge_to"]) == ('{"temperature_c":85}', None)
