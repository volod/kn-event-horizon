"""One Python policy for PostGIS, schema roles, and default privileges, as SQLAlchemy constructs."""

from collections.abc import Iterator
from contextlib import contextmanager

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts.schemas import platform_policy
from kn.db.access import APPEND, READ, SEQUENCE, table_rights
from kn.db.analyst import ANALYST, ANALYST_SCHEMA, limit_analyst
from kn.db.catalog import (
    PG_CLASS,
    PG_MEMBERS,
    PG_NAMESPACE,
    PG_ROLES,
    TABLE_KINDS,
    UNSAFE_ROLE_ATTRIBUTES,
)
from kn.db.event_lock import install_event_lock
from kn.db.statements import (
    PUBLIC,
    AlterRole,
    AlterSchemaOwner,
    CreateExtension,
    CreateRole,
    GrantMembership,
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
    "NOSUPERUSER",
    "NOCREATEDB",
    "NOCREATEROLE",
    "NOREPLICATION",
    "NOBYPASSRLS",
    "INHERIT",
)
# The logins of KN commands hold one role kind in every schema. The analyst reads one schema.
LOGINS = {"kn_loader": "loader", "kn_reader": "reader"}
ALL_LOGINS = (*LOGINS, ANALYST)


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
        for kind in ROLE_KINDS:
            role = role_name(schema, kind)
            _role(connection, role, login=False)
            connection.execute(Privileges("GRANT", ("CONNECT",), "DATABASE", database, (role,)))
        connection.execute(sa.schema.CreateSchema(schema, if_not_exists=True))
        connection.execute(AlterSchemaOwner(schema, role_name(schema, "owner")))
    for login in ALL_LOGINS:
        _role(connection, login, login=True)
    limit_analyst(connection)
    actual = {(group, member) for group, member, *_ in memberships(connection)}
    for group, member in sorted(expected_memberships() - actual):
        connection.execute(GrantMembership(group, member))
    for schema in SCHEMAS:
        _grants(connection, schema)
    install_event_lock(connection)


def _role(connection: Connection, name: str, *, login: bool) -> None:
    # Avoid writes to converged cluster-wide roles shared with other databases.
    converged = connection.scalar(
        sa.select(
            sa.and_(
                PG_ROLES.c.rolinherit,
                PG_ROLES.c.rolcanlogin == login,
                *(~column for column in UNSAFE_ROLE_ATTRIBUTES),
            )
        ).where(PG_ROLES.c.rolname == name)
    )
    if converged is None:
        connection.execute(CreateRole(name))
    if not converged:
        connection.execute(AlterRole(name, ("LOGIN" if login else "NOLOGIN", *ROLE_ATTRIBUTES)))


def expected_memberships() -> set[tuple[str, str]]:
    return {
        (role_name(schema, kind), login) for login, kind in LOGINS.items() for schema in SCHEMAS
    } | {(role_name(ANALYST_SCHEMA, "reader"), ANALYST)}


def memberships(connection: Connection) -> set[tuple[str, str, bool, bool, bool]]:
    edges = PG_MEMBERS.c
    group = sa.func.pg_get_userbyid(edges.roleid)
    member = sa.func.pg_get_userbyid(edges.member)
    managed = [role_name(schema, kind) for schema in SCHEMAS for kind in ROLE_KINDS] + list(
        ALL_LOGINS
    )
    query = sa.select(
        group, member, edges.admin_option, edges.inherit_option, edges.set_option
    ).where(group.in_(managed) | member.in_(managed))
    return {
        (str(g), str(m), bool(a), bool(i), bool(s)) for g, m, a, i, s in connection.execute(query)
    }


def _grants(connection: Connection, schema: str) -> None:
    owner, loader, reader = (role_name(schema, kind) for kind in ROLE_KINDS)
    revoked = (PUBLIC, loader, reader, *ALL_LOGINS)
    connection.execute(Privileges("REVOKE", ("ALL",), "SCHEMA", schema, revoked))
    connection.execute(Privileges("GRANT", ("USAGE",), "SCHEMA", schema, (loader, reader)))
    objects: tuple[tuple[ObjectKind, ObjectKind], ...] = (
        ("ALL TABLES IN SCHEMA", "TABLES"),
        ("ALL SEQUENCES IN SCHEMA", "SEQUENCES"),
    )
    for existing, future in objects:
        connection.execute(Privileges("REVOKE", ("ALL",), existing, schema, revoked))
        connection.execute(
            Privileges("REVOKE", ("ALL",), future, None, revoked, defaults=(owner, schema))
        )
    connection.execute(Privileges("GRANT", READ, "ALL TABLES IN SCHEMA", schema, (reader,)))
    connection.execute(Privileges("GRANT", SEQUENCE, "ALL SEQUENCES IN SCHEMA", schema, (loader,)))
    names: sa.ScalarResult[str] = connection.scalars(
        sa.select(PG_CLASS.c.relname)
        .join(PG_NAMESPACE, PG_NAMESPACE.c.oid == PG_CLASS.c.relnamespace)
        .where(PG_NAMESPACE.c.nspname == schema, PG_CLASS.c.relkind.in_(TABLE_KINDS))
    )
    for name in names:
        connection.execute(
            Privileges("GRANT", table_rights(schema, name), "TABLE", name, (loader,), schema=schema)
        )
    defaults: tuple[tuple[tuple[str, ...], ObjectKind, str], ...] = (
        (APPEND, "TABLES", loader),
        (READ, "TABLES", reader),
        (SEQUENCE, "SEQUENCES", loader),
    )
    for rights, kind, role in defaults:
        connection.execute(
            Privileges("GRANT", rights, kind, None, (role,), defaults=(owner, schema))
        )
