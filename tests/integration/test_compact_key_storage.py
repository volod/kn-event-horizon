"""PostgreSQL itself refuses a key of another kind, a dangling reference and changed content.

The statements bind native values, so no conversion of KN's own code stands in front of the checks.
"""

from typing import Any
from uuid import UUID

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection
from sqlalchemy.exc import IntegrityError

from kn.evidence.store import evidence_tables, record
from kn.keys.forms import KeyFormError
from tests.evidence.fixtures import claim, one_of_each
from tests.sample_keys import archive_id, sample_key


def _native(text: str) -> UUID:
    return UUID(text.rpartition("-")[2] if not text.startswith(("urn:", "kn:")) else text[-36:])


def _update(connection: Connection, table: str, column: str, value: object) -> None:
    connection.execute(sa.text(f"UPDATE evidence.{table} SET {column} = :value"), {"value": value})


@pytest.mark.parametrize(
    ("table", "column", "value"),
    [
        ("claims", "record_id", _native(sample_key("claim"))),
        ("claims", "record_id", _native(archive_id("record"))),
        ("claims", "kn_id", _native(sample_key("srcrecord"))),
        ("claims", "source_version_id", b"short"),
        ("evidence_records", "fetch_id", _native(sample_key("evidence"))),
        ("evidence_records", "archive_record_id", _native(sample_key("stagedfetch"))),
        ("review_items", "item_id", _native(sample_key("idreview"))),
    ],
)
def test_a_value_of_another_form_violates_the_check(
    seeded_connection: Connection, table: str, column: str, value: object
) -> None:
    connection = seeded_connection
    record(connection, one_of_each())
    with (
        pytest.raises(IntegrityError, match=f"ck_{table}_{column}_key"),
        connection.begin_nested(),
    ):
        _update(connection, table, column, value)


def test_a_reference_to_no_stored_row_violates_the_foreign_key(
    seeded_connection: Connection,
) -> None:
    connection = seeded_connection
    record(connection, one_of_each())
    with pytest.raises(IntegrityError, match="fk_claims_evidence_id"), connection.begin_nested():
        _update(connection, "claims", "evidence_id", _native(sample_key("evidence", "absent")))
        connection.exec_driver_sql("SET CONSTRAINTS ALL IMMEDIATE")


def test_changed_content_under_a_stored_key_is_refused(seeded_connection: Connection) -> None:
    connection, tables = seeded_connection, evidence_tables()
    stored = claim()
    assert record(connection, [stored])
    changed: dict[str, Any] = {**stored.row(), "original_value": "1251 kg"}
    with pytest.raises(IntegrityError, match="pk_claims"), connection.begin_nested():
        connection.execute(tables["claims"].insert(), changed)
    _update(connection, "claims", "original_value", "1251 kg")
    with pytest.raises(ValueError, match="different content"):
        record(connection, [stored])


def test_a_retired_key_never_reaches_a_statement(seeded_connection: Connection) -> None:
    claims = evidence_tables()["claims"]
    with pytest.raises(KeyFormError, match="claim key"):
        seeded_connection.execute(sa.select(claims).where(claims.c.claim_key == "a" * 64))
