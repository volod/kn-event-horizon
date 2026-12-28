"""KN reads every accepted time, whatever time zone its environment sets."""

from datetime import datetime

import pytest
import sqlalchemy as sa
from psycopg.conninfo import conninfo_to_dict

from kn.db.connection import engine_from_env
from kn.instants import utc
from tests.instants import LIMITS
from tests.integration.harness import IntegrationDatabase

INSTANTS = tuple(utc(datetime.fromisoformat(value)) for value in LIMITS)


def _read(connection: sa.Connection) -> tuple[datetime, ...]:
    columns = (sa.literal(value, sa.DateTime(timezone=True)) for value in INSTANTS)
    return tuple(connection.execute(sa.select(*columns)).one())


# East of UTC the last instant falls into the year 10000, and west of it the first into 1 BC. PGTZ
# also overrides the zone of the server, the database and the role.
@pytest.mark.parametrize("zone", ["Europe/Kyiv", "America/New_York"])
def test_every_kn_session_reads_both_ends_of_the_calendar(
    integration_database: IntegrationDatabase, monkeypatch: pytest.MonkeyPatch, zone: str
) -> None:
    params = conninfo_to_dict(integration_database.conninfo)
    url = sa.URL.create(
        "postgresql",
        username=params["user"],
        password=integration_database.password or params.get("password"),
        host=params["host"],
        port=int(params["port"]),
        database=params["dbname"],
    )
    monkeypatch.setenv("KN_DATABASE_URL", url.render_as_string(hide_password=False))
    monkeypatch.delenv("KN_DATABASE_PASSWORD_FILE", raising=False)
    monkeypatch.setenv("PGTZ", zone)
    engine = engine_from_env()
    try:
        with engine.connect() as first, engine.connect() as second:
            assert _read(first) == INSTANTS
            assert _read(second) == INSTANTS
            # A setting made inside the transaction would end with it.
            first.rollback()
            assert _read(first) == INSTANTS
            first.invalidate()
            first.rollback()
            assert _read(first) == INSTANTS
    finally:
        engine.dispose()
