"""Rebuild loads reviewed vocabulary as DML and preserves stable content across reruns."""

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts.sqlalchemy import metadata
from kn.db.rebuild import rebuild
from kn.db.seeds import load_reviewed_seeds
from kn.semantic.seeds import reviewed_snapshot
from kn.semantic.structure import semantic_contract
from tests.semantic.test_authored_seeds import SCHEMES


def stored_snapshot(connection: Connection) -> dict[str, list[dict]]:
    model = metadata(semantic_contract())
    return {
        name: [
            dict(row)
            for row in connection.execute(
                sa.select(model.tables["semantic." + name]).order_by(
                    *model.tables["semantic." + name].primary_key.columns
                )
            ).mappings()
        ]
        for name in reviewed_snapshot()
    }


def _assert_source_text(snapshot: dict[str, list[dict]]) -> None:
    assert {row["locale"] for row in snapshot["labels"]} == {"en"}
    assert all(
        (row["definition"] is not None) == (row["namespace_id"].removeprefix("space.") in SCHEMES)
        for row in snapshot["terms"]
        if row["kind"] == "concept"
    )


def _assert_mappings(snapshot: dict[str, list[dict]]) -> None:
    rows = snapshot["concept_mappings"]
    crosswalk = [row for row in rows if row["id"].startswith("core.")]
    assert (len(rows) - len(crosswalk), len(crosswalk)) == (69, 132)


def test_reviewed_seeds_rebuild_twice_idempotency_and_conflict(
    rebuild_connection: Connection,
) -> None:
    connection = rebuild_connection
    rebuild(connection)
    first = stored_snapshot(connection)
    expected = reviewed_snapshot()
    assert len(first["terms"]) == 1418
    _assert_mappings(first)
    _assert_source_text(first)
    assert sum(row["verification_state"] == "verified" for row in first["concept_schemes"]) == 4
    for name, rows in expected.items():
        assert len(first[name]) == len(rows)
        assert {
            tuple(sorted((key, value) for key, value in row.items() if value is not None))
            for row in rows
        } == {
            tuple(sorted((key, value) for key, value in row.items() if value is not None))
            for row in first[name]
        }
    load_reviewed_seeds(connection)
    assert stored_snapshot(connection) == first
    assert connection.scalar(sa.text("SELECT current_user = session_user"))
    rebuild(connection)
    assert stored_snapshot(connection) == first
    assert connection.scalar(sa.text("SELECT count(*) FROM semantic.entity_tags")) == 0
    with pytest.raises(ValueError, match="conflicts"), connection.begin_nested():
        connection.exec_driver_sql(
            "UPDATE semantic.terms SET definition='changed' WHERE code='S01'"
        )
        load_reviewed_seeds(connection)
    assert stored_snapshot(connection) == first
