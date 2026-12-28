"""A database built under another key registry snapshot is refused before anything changes."""

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts.registry import marker_table, registered_contracts
from kn.db.governance import KeyRegistryChanged, verify_contracts
from kn.db.rebuild import rebuild
from kn.keys.registry import KN_REGISTRY_SHA256
from tests.integration.evidence_fixtures import seed_evidence_fixture
from tests.integration.test_model_baseline import _snapshot

OTHER = "0" * 64


def test_a_rebuild_under_another_registry_snapshot_changes_nothing(
    seeded_connection: Connection,
) -> None:
    connection, marker = seeded_connection, marker_table()
    stored = set(connection.scalars(sa.select(marker.c.key_registry_digest)))
    assert stored == {KN_REGISTRY_SHA256}
    assert seed_evidence_fixture(connection)
    one = registered_contracts()[-1].contract_id
    connection.execute(
        marker.update().where(marker.c.contract_id == one).values(key_registry_digest=OTHER)
    )
    before = _snapshot(connection, registered_contracts())
    with pytest.raises(KeyRegistryChanged, match="another key registry snapshot"):
        rebuild(connection)
    assert _snapshot(connection, registered_contracts()) == before
    with pytest.raises(ValueError, match="digest drift"):
        verify_contracts(connection)


def test_a_database_from_before_the_marker_held_a_snapshot_is_rebuilt(
    rebuild_connection: Connection,
) -> None:
    rebuild_connection.exec_driver_sql(
        "ALTER TABLE system.installed_contracts DROP COLUMN key_registry_digest"
    )
    rebuild(rebuild_connection)
    verify_contracts(rebuild_connection)
