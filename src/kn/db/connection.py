"""Password-file connections without secrets in URLs, logs, or exceptions."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection, Engine, make_url
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.pool import ConnectionPoolEntry

from kn.db.platform import share_platform

SESSION_TIME_ZONE = "UTC"


def engine_from_env() -> Engine:
    value = os.environ.get("KN_DATABASE_URL")
    if not value:
        raise ValueError("KN_DATABASE_URL is required; use the Make database targets")
    url = make_url(value)
    if url.get_backend_name() != "postgresql":
        raise ValueError("deployment requires PostgreSQL")
    password_file = os.environ.get("KN_DATABASE_PASSWORD_FILE")
    password = Path(password_file).read_text().rstrip("\r\n") if password_file else url.password
    if not password:
        raise ValueError("a non-empty database password or password file is required")
    engine = sa.create_engine(
        url.set(drivername="postgresql+psycopg", password=password),
        hide_parameters=True,
        connect_args={"connect_timeout": 10},
    )
    _set_time_zone(engine)
    return engine


def _set_time_zone(engine: Engine) -> None:
    """Give every new session of the engine the one zone in which psycopg can load every stored time.

    psycopg converts a loaded time to the zone of the session, and a time near an end of the calendar
    has no local value in some zones. A statement sets the zone, because libpq sends `PGTZ` after the
    connection options, so `PGTZ` would override an option.
    """
    statement = sa.select(sa.func.set_config("TimeZone", SESSION_TIME_ZONE, False)).compile(
        dialect=engine.dialect
    )

    @sa.event.listens_for(engine, "connect")
    def set_time_zone(session: DBAPIConnection, _: ConnectionPoolEntry) -> None:
        cursor = session.cursor()
        cursor.execute(str(statement), statement.params)
        cursor.close()
        # A rollback of the first transaction would undo the setting.
        session.commit()


@contextmanager
def read_transaction(engine: Engine, **options: Any) -> Iterator[Connection]:
    """One transaction for a command that reads several KN tables; `options` configure it.

    Two reads without the platform lock can deadlock with a rebuild that starts between them.
    """
    with engine.connect() as base:
        connection = base.execution_options(**options)
        with share_platform(connection), connection.begin():
            yield connection
