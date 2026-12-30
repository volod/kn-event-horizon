"""PostgreSQL shows every class of an object with its evidence, and a rebuild gives the same rows."""

from itertools import permutations
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts.sqlalchemy import metadata
from kn.db.rebuild import rebuild
from kn.identity import lifecycle, store
from kn.identity.journal import Journal
from kn.identity.lifecycle_reviews import ReviewDetails
from kn.identity.matching.ingest import submit
from kn.identity.model import Reclassify
from kn.interchange.export.query import read_snapshot
from tests.identity.fixtures import LEI, NOW
from tests.identity.test_matching import observation, profile
from tests.integration.test_identity_lifecycle import REVIEWER
from tests.integration.test_model_baseline import _snapshot

FAMILY, MODEL, PART = "core.product_family", "core.product_model", "core.manufacturer_part"
STATEMENTS = metadata(store.contract()).tables["identity.object_classes"]


def _state(connection: Connection, journal: Journal, entity_class: str, version: str = "1") -> str:
    """One source for each class. All of them name the object by one authoritative identifier."""
    receipt = submit(
        connection,
        journal,
        profile(entity_class),
        observation({}, lei=LEI, source=f"fixture:{entity_class}", version=version),
        actor="engine:test",
        evidence=f"archive:{entity_class}",
    )
    assert receipt.kn_id is not None
    return receipt.kn_id


def _statements(connection: Connection, *, active: bool = False) -> list[tuple[Any, ...]]:
    query = sa.select(STATEMENTS)
    if active:
        query = query.where(STATEMENTS.c.ended_event.is_(None))
    return sorted(
        (row["entity_class"], row["record_id"], row["evidence"])
        for row in connection.execute(query).mappings()
    )


def test_three_sources_give_one_object_three_classes_in_every_order(
    seeded_connection: Connection, tmp_path: Path
) -> None:
    connection, results = seeded_connection, []
    for number, order in enumerate(permutations((FAMILY, MODEL, PART))):
        journal = Journal(tmp_path / str(number))
        with connection.begin_nested() as attempt:
            (kn_id,) = {_state(connection, journal, item) for item in order}
            exported = read_snapshot(connection, "internal").objects
            assert [(item.kn_id, item.class_id) for item in exported] == [
                (kn_id, item) for item in sorted(order)
            ]
            results.append(_statements(connection))
            attempt.rollback()
    assert [(row[0], row[2]) for row in results[0]] == [
        (item, f"archive:{item}") for item in sorted((FAMILY, MODEL, PART))
    ]
    assert all(result == results[0] for result in results)


def test_an_ended_class_stays_readable_and_a_rebuild_gives_the_same(
    seeded_connection: Connection, tmp_path: Path
) -> None:
    connection, journal = seeded_connection, Journal(tmp_path)
    kn_id = _state(connection, journal, MODEL)
    assert _state(connection, journal, PART) == kn_id
    details = ReviewDetails(
        request_id="end", performed_at=NOW, reason="Not a part", evidence="archive:review"
    )
    change = Reclassify(kn_id=kn_id, added=FAMILY, ended=PART)
    lifecycle.submit(connection, journal, change, details, lambda: REVIEWER, lambda: NOW)
    both = [(MODEL, f"archive:{MODEL}"), (FAMILY, "archive:review")]
    active = [(row[0], row[2]) for row in _statements(connection, active=True)]
    assert active == sorted(both)
    assert {row[0] for row in _statements(connection)} == {MODEL, PART, FAMILY}
    assert _state(connection, journal, PART, version="2") == kn_id
    assert {row[0] for row in _statements(connection, active=True)} == {MODEL, PART, FAMILY}
    assert len(_statements(connection)) == 4

    before, content = _snapshot(connection, [store.contract()]), journal.path.read_bytes()
    rebuild(connection, data_dir=tmp_path)
    assert _snapshot(connection, [store.contract()]) == before
    assert journal.path.read_bytes() == content
