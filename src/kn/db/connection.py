"""Password-file connections without secrets in URLs, logs, or exceptions."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Literal

import psycopg
import sqlalchemy as sa
from sqlalchemy.engine import Connection, Engine, make_url
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.pool import ConnectionPoolEntry

from kn.db.analyst import ANALYST
from kn.db.platform import LOGINS, share_platform
from kn.quality.project_root import discover_project_root

SESSION_TIME_ZONE = "UTC"


type Role = Literal["reader", "loader", "analyst", "postgres"]


def login_password(role: str) -> str:
    value = os.environ.get(f"KN_{role.upper()}_PASSWORD_FILE")
    if value:
        path = Path(value)
        if not path.is_absolute():
            path = discover_project_root() / path
        try:
            secret = path.read_text(encoding="utf-8").rstrip("\r\n")
        except (OSError, UnicodeError):
            secret = ""
        if secret and "\x00" not in secret:
            return secret
    raise ValueError(f"a non-empty database password file is required for {role}")


def provision_logins(connection: Connection) -> None:
    """libpq computes SCRAM verifiers locally, outside SQLAlchemy statement logging."""
    secrets = {login: login_password(role) for login, role in LOGINS.items()}
    secrets[ANALYST] = login_password("analyst")
    set_passwords(connection, secrets)


def set_passwords(connection: Connection, secrets: dict[str, str]) -> None:
    """Every login has a password of its own, also apart from the administrator."""
    if len({*secrets.values(), login_password("postgres")}) != len(secrets) + 1:
        raise ValueError("database logins need distinct passwords")
    session = connection.connection.driver_connection
    assert isinstance(session, psycopg.Connection)
    try:
        for login, password in secrets.items():
            session.pgconn.change_password(login.encode(), password.encode())
    except psycopg.Error:
        raise ValueError("could not provision database logins") from None


def engine_from_env(role: Role = "reader") -> Engine:
    value = os.environ.get("KN_DATABASE_URL")
    if not value:
        raise ValueError("KN_DATABASE_URL is required; use the Make database targets")
    invalid = "expected a PostgreSQL address without credentials or options"
    try:
        url = make_url(value)
    except (sa.exc.ArgumentError, ValueError):
        raise ValueError(invalid) from None
    if (
        url.get_backend_name() != "postgresql"
        or url.username is not None
        or url.password is not None
        or url.query
        or not url.host
        or not url.database
    ):
        raise ValueError(invalid)
    username = "postgres" if role == "postgres" else f"kn_{role}"
    engine = sa.create_engine(
        url.set(drivername="postgresql+psycopg", username=username),
        hide_parameters=True,
        connect_args={"connect_timeout": 10, "password": login_password(role)},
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
