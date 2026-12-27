"""A database per test process, cloned from a governed template built once per test session.

Integration tests rebuild the KN schemas, so two processes that share a database collide. Each
test session draws a token and holds a session-level advisory lock on it in the configured
database while it runs (`TestSession`, in the controller process). Its databases are named
`kn_test_<token>_template` and `kn_test_<token>_w<pid>`:

- the first process that needs a database builds the template with the deployment upgrade
  (`kn db upgrade`), under a second advisory lock, and closes it to connections;
- every process clones it (`CREATE DATABASE ... TEMPLATE`), converges the platform policy on the
  clone (database privileges are not copied), and points `KN_TEST_DATABASE_URL` at it;
- a test that needs a database of its own uses `scratch_database`, named
  `kn_test_<token>_<label>_<suffix>` and dropped after the test: an empty one, or with `governed`
  a clone of the template, which costs a fraction of creating the KN schemas again;
- a process drops its clone when it ends, and the session drops every database of its token;
- a starting session drops the databases of every token whose lock is free: those of a run that
  was killed before its teardown.

Advisory locks belong to one database, so every lock here is taken in the server's maintenance
database, `postgres`, whichever database the configuration names: a session configured with a
worker clone, such as a nested test session, still sees the locks of the session that owns it.
"""

import os
import re
import secrets
import time
from collections.abc import Iterable, Iterator, Mapping, MutableMapping
from contextlib import contextmanager
from types import TracebackType

import sqlalchemy as sa
from psycopg import errors, sql
from psycopg.conninfo import make_conninfo

from kn.db.platform import apply_platform
from kn.db.seeds import load_reviewed_seeds
from kn.operations import database_operation
from tests.integration.fast_rebuild import REBUILD, verified_fingerprint
from tests.integration.harness import (
    DATABASE_URL_VARIABLE,
    TOKEN_DIGITS,
    Connection,
    HarnessError,
    IntegrationDatabase,
    lock_new_token,
    try_lock,
    unlock,
)

TOKEN_VARIABLE = "KN_TEST_SESSION_TOKEN"
# pytest-xdist sets this in each worker process.
XDIST_WORKER_VARIABLE = "PYTEST_XDIST_WORKER"
NO_SESSION = (
    "parallel test workers need a test session, which the controller could not open; check that "
    "the server has the maintenance database postgres, or run in one process with "
    "PYTEST_WORKERS=0"
)
DATABASE_PREFIX = "kn_test_"
TEMPLATE_SUFFIX = "template"
DATABASE_NAME = re.compile(rf"^{DATABASE_PREFIX}([0-7][0-9a-f]{{{TOKEN_DIGITS - 1}}})_[a-z0-9_]+$")
SCRATCH_LABEL = re.compile(r"^[a-z][a-z0-9_]{0,29}$")
SCRATCH_SUFFIX_BYTES = 4
# Lock classes: "KNTD" marks a live session, "KNTB" serializes the template build.
SESSION_LOCK_CLASS = 0x4B4E5444
BUILD_LOCK_CLASS = 0x4B4E5442
COORDINATION_DATABASE = "postgres"
# A clone fails while another session briefly reads the template (autovacuum, a racing clone).
CLONE_ATTEMPTS = 20
CLONE_RETRY_SECONDS = 0.5


def coordination(database: IntegrationDatabase) -> IntegrationDatabase:
    """The same server and login in the database where the advisory locks of tests live."""
    conninfo = make_conninfo(database.conninfo, dbname=COORDINATION_DATABASE)
    return IntegrationDatabase(conninfo, database.password)


def database_name(token: int, suffix: str) -> str:
    return f"{DATABASE_PREFIX}{token:0{TOKEN_DIGITS}x}_{suffix}"


def session_databases(connection: Connection) -> dict[int, list[str]]:
    """The test databases on the server, by session token."""
    rows = connection.execute(
        "SELECT datname FROM pg_catalog.pg_database WHERE datname ~ %s ORDER BY datname",
        [DATABASE_NAME.pattern],
    ).fetchall()
    by_token: dict[int, list[str]] = {}
    for (name,) in rows:
        match = DATABASE_NAME.match(name)
        if match:
            by_token.setdefault(int(match[1], 16), []).append(name)
    return by_token


def drop_databases(connection: Connection, names: Iterable[str]) -> None:
    for name in names:
        statement = sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
        connection.execute(statement)


@contextmanager
def scratch_database(
    database: IntegrationDatabase,
    label: str,
    environ: Mapping[str, str] = os.environ,
    *,
    governed: bool = False,
) -> Iterator[str]:
    """Create a database for one test and drop it afterwards; yield its name.

    It is empty, or with `governed` it holds the KN schemas as the deployment upgrade makes them.

    In a test session it is named under the session token, so the next session drops it when a
    killed run never reached the drop.
    """
    if not SCRATCH_LABEL.fullmatch(label):
        raise ValueError(f"a test database label must match {SCRATCH_LABEL.pattern}, got {label!r}")
    token = environ.get(TOKEN_VARIABLE, "")
    session = f"{int(token, 16):0{TOKEN_DIGITS}x}_" if token else ""
    name = f"{DATABASE_PREFIX}{session}{label}_{secrets.token_hex(SCRATCH_SUFFIX_BYTES)}"
    with database.connect(autocommit=True) as admin:
        if governed and token:
            _clone(admin, database_name(int(token, 16), TEMPLATE_SUFFIX), name)
        else:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:
        if governed:
            target = IntegrationDatabase(
                make_conninfo(database.conninfo, dbname=name), database.password
            )
            if token:
                _converge(target)
            else:
                _upgrade(target)
        yield name
    finally:
        with database.connect(autocommit=True) as admin:
            drop_databases(admin, [name])


class TestSession:
    """The token of one test session, its liveness lock, and the cleanup of its databases."""

    __test__ = False

    def __init__(self, connection: Connection, token: int) -> None:
        self._connection = connection
        self.token = token
        self.dropped: list[str] = []

    @classmethod
    def open(cls, database: IntegrationDatabase) -> "TestSession":
        connection = coordination(database).connect(autocommit=True)
        try:
            session = cls(connection, lock_new_token(connection, SESSION_LOCK_CLASS))
            session._drop_orphans()
        except BaseException:
            connection.close()
            raise
        return session

    def close(self) -> None:
        """Drop every database of this session and release its lock."""
        try:
            drop_databases(
                self._connection, session_databases(self._connection).get(self.token, [])
            )
        finally:
            self._connection.close()

    def _drop_orphans(self) -> None:
        for token, names in session_databases(self._connection).items():
            if token == self.token:
                drop_databases(self._connection, names)
            elif try_lock(self._connection, SESSION_LOCK_CLASS, token):
                try:
                    drop_databases(self._connection, names)
                    self.dropped.extend(names)
                finally:
                    unlock(self._connection, SESSION_LOCK_CLASS, token)


class WorkerDatabase:
    """The clone that one test process uses; a context that drops it on exit."""

    def __init__(
        self, base: IntegrationDatabase, name: str, environ: MutableMapping[str, str]
    ) -> None:
        self._base = base
        self.name = name
        self.database = IntegrationDatabase(
            make_conninfo(base.conninfo, dbname=name), base.password
        )
        self._environ = environ
        self._previous = environ.get(DATABASE_URL_VARIABLE)

    @classmethod
    def open(
        cls,
        base: IntegrationDatabase,
        environ: MutableMapping[str, str],
        process: int | None = None,
    ) -> "WorkerDatabase | None":
        """Clone the session template for this process, or None outside a test session."""
        value = environ.get(TOKEN_VARIABLE, "")
        if not value:
            # Workers that shared the configured database would rebuild each other's schemas.
            if environ.get(XDIST_WORKER_VARIABLE):
                raise HarnessError(NO_SESSION)
            return None
        try:
            token = int(value, 16)
        except ValueError:
            raise HarnessError(f"{TOKEN_VARIABLE} is not a session token: {value!r}") from None
        template = database_name(token, TEMPLATE_SUFFIX)
        name = database_name(token, f"w{os.getpid() if process is None else process}")
        with coordination(base).connect(autocommit=True) as admin:
            _build_template(base, admin, token, template)
            _clone(admin, template, name)
            REBUILD.verified = _comment(admin, template)
        worker = cls(base, name, environ)
        _converge(worker.database)
        environ[DATABASE_URL_VARIABLE] = worker.database.conninfo
        return worker

    def __enter__(self) -> IntegrationDatabase:
        return self.database

    def __exit__(
        self,
        kind: type[BaseException] | None,
        value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if self._previous is None:
            self._environ.pop(DATABASE_URL_VARIABLE, None)
        else:
            self._environ[DATABASE_URL_VARIABLE] = self._previous
        with coordination(self._base).connect(autocommit=True) as admin:
            drop_databases(admin, [self.name])


def _engine(database: IntegrationDatabase) -> sa.Engine:
    return sa.create_engine("postgresql+psycopg://", creator=database.connect)


def _upgrade(database: IntegrationDatabase) -> None:
    engine = _engine(database)
    try:
        database_operation("upgrade", engine)
    finally:
        engine.dispose()


def _build_template(
    base: IntegrationDatabase, admin: Connection, token: int, template: str
) -> None:
    """Build the template once per session; other processes wait on the build lock."""
    admin.execute("SELECT pg_advisory_lock(%s::int4, %s::int4)", [BUILD_LOCK_CLASS, token])
    try:
        exists = admin.execute(
            "SELECT 1 FROM pg_catalog.pg_database WHERE datname = %s", [template]
        ).fetchone()
        if exists:
            return
        identifier = sql.Identifier(template)
        admin.execute(sql.SQL("CREATE DATABASE {}").format(identifier))
        target = IntegrationDatabase(make_conninfo(base.conninfo, dbname=template), base.password)
        try:
            _upgrade(target)
            engine = _engine(target)
            try:
                with engine.begin() as connection:
                    load_reviewed_seeds(connection)
                    verified = verified_fingerprint(connection)
            finally:
                engine.dispose()
        except BaseException:
            drop_databases(admin, [template])
            raise
        # Every worker reads the proof from here, so none repeats the full rebuild for it.
        admin.execute(
            sql.SQL("COMMENT ON DATABASE {} IS {}").format(identifier, sql.Literal(verified))
        )
        admin.execute(sql.SQL("ALTER DATABASE {} WITH ALLOW_CONNECTIONS false").format(identifier))
    finally:
        admin.execute("SELECT pg_advisory_unlock(%s::int4, %s::int4)", [BUILD_LOCK_CLASS, token])


def _comment(admin: Connection, name: str) -> str | None:
    row = admin.execute(
        "SELECT shobj_description(oid, 'pg_database') FROM pg_catalog.pg_database WHERE datname = %s",
        [name],
    ).fetchone()
    return None if row is None else row[0]


def _clone(admin: Connection, template: str, name: str) -> None:
    statement = sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
        sql.Identifier(name), sql.Identifier(template)
    )
    for attempt in range(CLONE_ATTEMPTS):
        try:
            admin.execute(statement)
            return
        except errors.ObjectInUse:
            if attempt == CLONE_ATTEMPTS - 1:
                raise
            time.sleep(CLONE_RETRY_SECONDS)


def _converge(database: IntegrationDatabase) -> None:
    engine = _engine(database)
    try:
        with engine.begin() as connection:
            apply_platform(connection)
    finally:
        engine.dispose()
