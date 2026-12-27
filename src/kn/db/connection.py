"""Password-file connections without secrets in URLs, logs, or exceptions."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection, Engine, make_url

from kn.db.platform import share_platform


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
    return sa.create_engine(
        url.set(drivername="postgresql+psycopg", password=password),
        hide_parameters=True,
        connect_args={"connect_timeout": 10},
    )


@contextmanager
def read_transaction(engine: Engine, **options: Any) -> Iterator[Connection]:
    """One transaction for a command that reads several KN tables; `options` configure it.

    Two reads without the platform lock can deadlock with a rebuild that starts between them.
    """
    with engine.connect() as base:
        connection = base.execution_options(**options)
        with share_platform(connection), connection.begin():
            yield connection
