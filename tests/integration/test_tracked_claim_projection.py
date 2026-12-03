"""Tracker output round-trips through PostgreSQL into canonical fact projection."""

from datetime import timedelta
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.db.rebuild import rebuild
from kn.db.statements import SetConstraints
from kn.evidence.asof import facts_as_of
from kn.evidence.projection import history, write
from kn.evidence.ranking import Context
from kn.evidence.read import claims
from kn.evidence.records import Time
from kn.evidence.selection import Subject
from kn.evidence.store import evidence_contract, evidence_tables
from kn.identity import store
from kn.identity.journal import Journal
from kn.identity.tracking.delivery import Delivery
from tests.evidence.selection_fixtures import policy
from tests.identity.tracking_fixtures import (
    DOCUMENTS,
    PRICE,
    RECORD,
    T0,
    delivery,
    documents,
    link,
    link_existing,
    price,
)
from tests.integration.test_identity_tracking import _track
from tests.integration.test_model_baseline import _snapshot


def _deliveries(journal: Journal) -> tuple[str, list[Delivery]]:
    kn_id = link(journal, RECORD)
    newer = RECORD.model_copy(update={"key": "revision-2"})
    link_existing(journal, newer, kn_id)
    old_price = price("1.20").model_copy(update={"valid_from": Time(at=T0, precision="month")})
    new_price = price("1.30").model_copy(
        update={
            "valid_from": Time(at=T0 + timedelta(days=1), precision="day"),
            "published": Time(at=T0, precision="hour"),
        }
    )
    return kn_id, [
        delivery(old_price, fetch=1, sets=(documents("A"),)),
        delivery(new_price, fetch=2, sets=(documents("B"),), record=newer),
        delivery(fetch=3, sets=(documents("A", "B", "C"),)),
        delivery(fetch=4, sets=(documents("A"),)),
        delivery(fetch=5, sets=(documents(),), record=newer),
    ]


def _project(connection: Connection, kn_id: str) -> None:
    tables = evidence_tables()
    known = claims(connection, tables)
    prices = [row for row in known if row.field_id == PRICE]
    docs = [row for row in known if row.field_id == DOCUMENTS]
    stored_keys = connection.scalars(sa.select(tables["claims"].c.claim_key))
    assert {item.key for item in known} == set(stored_keys)
    assert len(prices) == 2 and all(item.source_item_key is not None for item in docs)
    priority = history(Subject(kn_id, PRICE, "{}"), prices, policy(), Context())
    union = history(Subject(kn_id, DOCUMENTS, "{}"), docs, policy(mode="accumulate"), Context())
    assert len(priority) == 2
    winner = next(row for row in prices if row.key == priority[-1].fact.claim_key)
    assert winner.published == Time(at=T0, precision="hour")
    assert priority[-1].fact.valid_from == Time(at=T0 + timedelta(days=1), precision="day")
    assert (priority[-1].fact.outcome, priority[-1].fact.deciding_criterion) == (
        "replaced",
        "data_time",
    )
    assert [{item.value.text for item in version.selection.chosen} for version in union] == [
        {"A"},
        {"A", "B"},
        {"A", "B", "C"},
        {"A", "B"},
        {"A"},
    ]
    assert write(connection, priority, tables) and write(connection, union, tables)
    current = connection.execute(facts_as_of(tables["canonical_facts"])).mappings().all()
    assert {row["fact_version_id"] for row in current} == {
        priority[-1].fact.key,
        union[-1].fact.key,
    }


def _check_references(connection: Connection) -> None:
    names = tuple(
        sorted(
            str(key.name)
            for table in evidence_tables().values()
            for key in table.foreign_key_constraints
        )
    )
    connection.execute(SetConstraints("evidence", names, deferred=False))


def test_tracked_claim_sets_and_times_project_and_rebuild(
    rebuild_connection: Connection,
    tmp_path: Path,
) -> None:
    connection = rebuild_connection
    journal = Journal(tmp_path)
    rebuild(connection, data_dir=tmp_path)
    kn_id, deliveries = _deliveries(journal)
    for item in deliveries[:3]:
        assert _track(connection, journal, item).written
    with pytest.raises(RuntimeError, match="interrupted"), connection.begin_nested():
        _track(connection, journal, deliveries[3])
        raise RuntimeError("interrupted")
    restarted = Journal(tmp_path)
    recovered = _track(connection, restarted, deliveries[3])
    assert sorted(item.change for item in recovered.tracked.changes) == [
        "not_stated",
        "removed",
        "removed",
        "unchanged",
    ]
    assert _track(connection, restarted, deliveries[3]).written == 0
    assert _track(connection, restarted, deliveries[4]).written

    _project(connection, kn_id)
    _check_references(connection)
    contracts = [store.contract(), evidence_contract()]
    before = _snapshot(connection, contracts)
    contents = journal.path.read_bytes()
    rebuild(connection, data_dir=tmp_path)
    for item in deliveries:
        assert _track(connection, restarted, item).written
    _project(connection, kn_id)
    _check_references(connection)
    assert _snapshot(connection, contracts) == before
    assert journal.path.read_bytes() == contents
