"""One Python policy for PostGIS, schema roles, and default privileges, as SQLAlchemy constructs."""

from collections.abc import Iterator
from contextlib import contextmanager

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts.schemas import platform_policy
from kn.db.catalog import PG_CLASS, PG_NAMESPACE, PG_ROLES, TABLE_KINDS, UNSAFE_ROLE_ATTRIBUTES
from kn.db.statements import (
    PUBLIC,
    AlterRole,
    AlterSchemaOwner,
    CreateExtension,
    CreateRole,
    LockTables,
    ObjectKind,
    Privileges,
    UpdateExtension,
)

POLICY = platform_policy()
SCHEMAS: tuple[str, ...] = tuple(POLICY["schemas"])
ROLE_KINDS: tuple[str, ...] = tuple(POLICY["roleKinds"])
LOCK_NAMESPACE = 0x4B4E4253
# The Alembic version table lives here.
MIGRATION_SCHEMA = "system"
VERSION_TABLE = "alembic_version"
EXTENSION = "postgis"
EXTENSION_SCHEMA = "public"
ROLE_ATTRIBUTES = (
    "NOLOGIN",
    "NOSUPERUSER",
    "NOCREATEDB",
    "NOCREATEROLE",
    "NOREPLICATION",
    "NOBYPASSRLS",
    "INHERIT",
)
LOADER_TABLE = ("SELECT", "INSERT", "UPDATE", "DELETE")
LOADER_SEQUENCE = ("USAGE", "SELECT")
READER_TABLE = ("SELECT",)


def role_name(schema: str, kind: str) -> str:
    return f"kn_{schema}_{kind}"


def lock_platform(connection: Connection) -> None:
    """Exclude other deployments, every source run and every reader until the transaction ends."""
    connection.execute(sa.select(sa.func.pg_advisory_xact_lock(LOCK_NAMESPACE, 0)))


@contextmanager
def share_platform(connection: Connection) -> Iterator[None]:
    """Keep deployments and rebuilds out while the caller's transactions run; other holders share.

    The session holds the lock, not a transaction. A repeatable snapshot is taken by the first
    statement of its transaction, so a lock inside that transaction would wait for a rebuild and then
    read the state before it. The connection has no open transaction on entry and on exit.
    """
    try:
        with connection.begin():
            connection.execute(sa.select(sa.func.pg_advisory_lock_shared(LOCK_NAMESPACE, 0)))
        yield
    finally:
        # If the session has died, PostgreSQL has already released its lock.
        if not connection.invalidated:
            with connection.begin():
                connection.execute(sa.select(sa.func.pg_advisory_unlock_shared(LOCK_NAMESPACE, 0)))


def lock_tables(connection: Connection) -> None:
    """Lock every table of the KN schemas for a caller that replaces them.

    Call it before `apply_platform`: its grants change the catalog row of each table, and an ANALYZE
    that already holds a lock on the table would wait for that row while the caller waits for the
    lock.
    """
    rows = connection.execute(
        sa.select(PG_NAMESPACE.c.nspname, PG_CLASS.c.relname)
        .join(PG_NAMESPACE, PG_NAMESPACE.c.oid == PG_CLASS.c.relnamespace)
        .where(PG_NAMESPACE.c.nspname.in_(SCHEMAS), PG_CLASS.c.relkind.in_(TABLE_KINDS))
        .order_by(PG_NAMESPACE.c.nspname, PG_CLASS.c.relname)
    ).all()
    if rows:
        tables = [sa.table(str(name), schema=str(schema)) for schema, name in rows]
        connection.execute(LockTables(tables))


def apply_platform(connection: Connection) -> None:
    """Converge roles and grants atomically under the same lock as schema deployment."""
    lock_platform(connection)
    connection.execute(CreateExtension(EXTENSION, EXTENSION_SCHEMA))
    connection.execute(UpdateExtension(EXTENSION))
    database = str(connection.scalar(sa.select(sa.func.current_database())))
    connection.execute(Privileges("REVOKE", ("ALL",), "DATABASE", database, (PUBLIC,)))
    connection.execute(Privileges("REVOKE", ("CREATE",), "SCHEMA", EXTENSION_SCHEMA, (PUBLIC,)))
    for schema in SCHEMAS:
        _roles(connection, schema, database)
        _grants(connection, schema)


def _roles(connection: Connection, schema: str, database: str) -> None:
    for kind in ROLE_KINDS:
        role = role_name(schema, kind)
        # Roles are cluster-wide. A role that already has its attributes is left untouched, so
        # converging one database never writes a catalog row that other databases share: such a
        # write blocks or fails concurrent deployments until its transaction ends.
        converged = connection.scalar(
            sa.select(
                sa.and_(PG_ROLES.c.rolinherit, *(~column for column in UNSAFE_ROLE_ATTRIBUTES))
            )
            .select_from(PG_ROLES)
            .where(PG_ROLES.c.rolname == role)
        )
        if converged is None:
            connection.execute(CreateRole(role))
        if not converged:
            connection.execute(AlterRole(role, ROLE_ATTRIBUTES))
        connection.execute(Privileges("GRANT", ("CONNECT",), "DATABASE", database, (role,)))
    connection.execute(sa.schema.CreateSchema(schema, if_not_exists=True))
    connection.execute(AlterSchemaOwner(schema, role_name(schema, "owner")))


def _grants(connection: Connection, schema: str) -> None:
    owner, loader, reader = (role_name(schema, kind) for kind in ROLE_KINDS)
    revoked = (PUBLIC, loader, reader)
    connection.execute(Privileges("REVOKE", ("ALL",), "SCHEMA", schema, revoked))
    connection.execute(Privileges("GRANT", ("USAGE",), "SCHEMA", schema, (loader, reader)))
    grants: tuple[tuple[tuple[str, ...], ObjectKind, ObjectKind, str], ...] = (
        (LOADER_TABLE, "ALL TABLES IN SCHEMA", "TABLES", loader),
        (LOADER_SEQUENCE, "ALL SEQUENCES IN SCHEMA", "SEQUENCES", loader),
        (READER_TABLE, "ALL TABLES IN SCHEMA", "TABLES", reader),
    )
    # Existing objects first, then the owner's defaults for objects created later.
    for privileges, existing, _, grantee in grants:
        connection.execute(Privileges("GRANT", privileges, existing, schema, (grantee,)))
    for privileges, _, future, grantee in grants:
        connection.execute(
            Privileges("GRANT", privileges, future, None, (grantee,), defaults=(owner, schema))
        )
