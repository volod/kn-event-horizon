"""PostgreSQL keeps the exchange ledger idempotent and refuses a second active binding."""

from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection
from sqlalchemy.exc import IntegrityError

from kn.contracts.sqlalchemy import metadata
from kn.db.rebuild import rebuild
from kn.interchange.ledger import apply, project
from kn.interchange.ledger.contract import ledger_contract
from kn.interchange.ledger.errors import LedgerError
from kn.interchange.load import load
from tests.integration.ledger_fixtures import assert_ledger_snapshot, seed_ledger_fixture
from tests.integration.test_model_baseline import _drain_references, _snapshot
from tests.interchange.ledger_fixture import RESOURCE, SECOND_RESOURCE, kn, representative
from tests.sample_keys import sample_key

pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[2]


def test_rebuild_replays_the_ledger_without_local_verification(
    rebuild_connection: Connection, tmp_path: Path
) -> None:
    connection = rebuild_connection
    rebuild(connection, data_dir=tmp_path)
    added = seed_ledger_fixture(connection)
    assert added > 0
    first = _snapshot(connection, [ledger_contract()])
    assert all(first.values())
    assert_ledger_snapshot(first)
    assert seed_ledger_fixture(connection) == 0
    decisions = connection.scalar(
        sa.text("SELECT count(*) FROM evidence.human_verification_decisions")
    )
    assert decisions == 0
    _drain_references(connection, ledger_contract())
    connection.exec_driver_sql("DROP SCHEMA interchange CASCADE")
    rebuild(connection, data_dir=tmp_path)
    assert seed_ledger_fixture(connection) == added
    assert _snapshot(connection, [ledger_contract()]) == first


def test_database_refuses_a_second_active_binding_and_a_changed_replay(
    rebuild_connection: Connection, tmp_path: Path
) -> None:
    connection = rebuild_connection
    rebuild(connection, data_dir=tmp_path)
    seed_ledger_fixture(connection)
    tables = {table.name: table for table in metadata(ledger_contract()).tables.values()}
    bindings = tables["bindings"]
    bound = {
        str(row["resource"]): dict(row)
        for row in connection.execute(
            sa.select(bindings).where(bindings.c.ended_at.is_(None))
        ).mappings()
    }
    assert set(bound) == {RESOURCE, SECOND_RESOURCE}
    assert len({(row["kn_id"], row["counterpart_key"]) for row in bound.values()}) == 1
    active = bound[RESOURCE]
    with (
        pytest.raises(IntegrityError, match="bindings_active_object_idx"),
        connection.begin_nested(),
    ):
        connection.execute(
            bindings.insert().values(
                **{
                    **active,
                    "binding_id": sample_key("xbinding"),
                    "binding_version": "9",
                    "kn_id": kn("a5"),
                }
            )
        )
    with (
        pytest.raises(IntegrityError, match="bindings_active_subject_idx"),
        connection.begin_nested(),
    ):
        connection.execute(
            bindings.insert().values(
                **{
                    **active,
                    "binding_id": sample_key("xbinding", "d"),
                    "binding_version": "7",
                    "counterpart_key": "part:1999",
                }
            )
        )
    with connection.begin_nested() as probe:
        connection.execute(
            bindings.insert().values(
                **{
                    **active,
                    "binding_id": sample_key("xbinding", "second"),
                    "binding_version": "8",
                    "status": "closed",
                    "ended_at": active["bound_at"],
                }
            )
        )
        assert connection.scalar(sa.select(sa.func.count()).select_from(bindings)) == 6
        probe.rollback()
    series = "a" * 64
    with connection.begin_nested() as probe:
        connection.execute(
            bindings.insert().values(
                **{
                    **active,
                    "binding_id": sample_key("xbinding", "e"),
                    "binding_version": "4",
                    "counterpart_key": "break:1",
                    "series": series,
                }
            )
        )
        with (
            pytest.raises(IntegrityError, match="bindings_active_subject_idx"),
            connection.begin_nested(),
        ):
            connection.execute(
                bindings.insert().values(
                    **{
                        **active,
                        "binding_id": sample_key("xbinding", "f"),
                        "binding_version": "5",
                        "counterpart_key": "break:2",
                        "series": series,
                    }
                )
            )
        probe.rollback()
    owners = tables["field_owners"]
    owner = dict(connection.execute(sa.select(owners).limit(1)).mappings().one())
    with pytest.raises(IntegrityError), connection.begin_nested():
        connection.execute(owners.insert().values(**{**owner, "field_id": None}))
    second = "counterpart" if owner["owner"] == "kn" else "kn"
    with pytest.raises(IntegrityError, match="field_owners"), connection.begin_nested():
        connection.execute(owners.insert().values(**{**owner, "owner": second}))
    projected = project(representative(load(ROOT)), load(ROOT))
    changed = {name: [dict(row) for row in items] for name, items in projected.items()}
    changed["bindings"][0]["rights"] = "forbidden"
    with pytest.raises(LedgerError) as error:
        apply(connection, changed)
    assert error.value.rule == "idempotency"
    assert "forbidden" not in error.value.hint
