"""A second writer that skips the typed rows gets the answers of the shared table from PostgreSQL."""

from collections.abc import Iterator
from datetime import datetime
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection
from sqlalchemy.exc import IntegrityError

from kn.supply.contract import supply_tables
from tests.contracts.stored_values import (
    ACCEPTED_DATES,
    ACCEPTED_TIMES,
    ADMITTED,
    ASSERTIONS,
    REFUSED_DATES,
)
from tests.integration.harness import IntegrationDatabase, ScratchSchemas
from tests.supply.fixtures import one_of_each

pytestmark = pytest.mark.integration
LIFECYCLE = "lifecycle_declarations"


@pytest.fixture
def declarations(
    integration_database: IntegrationDatabase, scratch_schemas: ScratchSchemas
) -> Iterator[tuple[Connection, dict[str, sa.Table]]]:
    """The declaration tables of the contract, which refer to no other table."""
    every = supply_tables(scratch_schemas.schema("stored_values"))
    tables = {name: every[name] for name in ADMITTED}
    engine = sa.create_engine("postgresql+psycopg://", creator=integration_database.connect)
    try:
        with engine.connect() as connection, connection.begin() as transaction:
            for table in tables.values():
                table.create(connection)
            yield connection, tables
            transaction.rollback()
    finally:
        engine.dispose()


def _stores(connection: Connection, table: sa.Table, **changes: Any) -> bool:
    """Whether SQL can store the fixture row of the table with these values; nothing remains."""
    row = next(row.row() for row in one_of_each() if table.name == row.TABLE)
    attempt = connection.begin_nested()
    try:
        connection.execute(table.insert().values(**{**row, **changes}))
    except IntegrityError as error:
        assert "violates check constraint" in str(error.orig)
        return False
    finally:
        attempt.rollback()
    return True


def test_sql_stores_only_dates_of_the_calendar(
    declarations: tuple[Connection, dict[str, sa.Table]],
) -> None:
    connection, tables = declarations
    values = (*ACCEPTED_DATES, *REFUSED_DATES)
    stored = {v for v in values if _stores(connection, tables[LIFECYCLE], effective_date=v)}
    assert stored == set(ACCEPTED_DATES)
    assert _stores(connection, tables[LIFECYCLE], effective_date=None)


def test_sql_stores_only_the_admitted_assertion_types(
    declarations: tuple[Connection, dict[str, sa.Table]],
) -> None:
    connection, tables = declarations
    stored = {
        name: {v for v in ASSERTIONS if _stores(connection, table, assertion_type=v)}
        for name, table in tables.items()
    }
    assert stored == ADMITTED


def test_a_stored_time_keeps_every_digit_that_a_datetime_holds(
    declarations: tuple[Connection, dict[str, sa.Table]],
) -> None:
    """PostgreSQL rounds a finer text literal before any check, so KN refuses it at each input."""
    connection, tables = declarations
    table = tables[LIFECYCLE]
    row = next(row.row() for row in one_of_each() if row.TABLE == LIFECYCLE)
    for value in ACCEPTED_TIMES.values():
        at = datetime.fromisoformat(value)
        attempt = connection.begin_nested()
        query = table.insert().values(**{**row, "observed_at": at}).returning(table.c.observed_at)
        assert connection.execute(query).scalar_one() == at
        attempt.rollback()
