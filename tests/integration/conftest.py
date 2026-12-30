"""Fixtures shared by the database integration tests."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.db.rebuild import rebuild
from tests.integration.harness import IntegrationDatabase
from tests.integration.recapture_support import instance  # noqa: F401
from tests.integration.review_support import review_database  # noqa: F401
from tests.integration.worker_databases import TOKEN_VARIABLE
from tests.interchange.inventree.import_support import (  # noqa: F401
    import_engine,
    instance_profile,
    instance_site,
)


@pytest.fixture
def rebuild_connection(
    integration_database: IntegrationDatabase, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[Connection]:
    """A development-mode transaction that is always rolled back, so rebuilds leave no trace."""
    monkeypatch.setenv("KN_ENVIRONMENT", "development")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    engine = sa.create_engine("postgresql+psycopg://", creator=integration_database.connect)
    try:
        with engine.connect() as connection, connection.begin() as transaction:
            yield connection
            transaction.rollback()
    finally:
        engine.dispose()


@pytest.fixture
def seeded_connection(rebuild_connection: Connection) -> Connection:
    """Use the worker's seeded template. Only a run without a clone needs local setup."""
    if not os.environ.get(TOKEN_VARIABLE):
        rebuild(rebuild_connection)
    return rebuild_connection
