"""Typed PostgreSQL statements that SQLAlchemy and Alembic have no construct for.

Roles, grants, default privileges, extensions, schema owners, role switches, and constraint timing
are DDL elements.
Each renders through the dialect's identifier preparer, so names are quoted when needed and no
statement is assembled from free text. Keywords come from fixed sets and are checked on creation.
"""

import re
from collections.abc import Sequence
from typing import Any, Literal

from sqlalchemy import Table, TableClause
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.schema import ExecutableDDLElement
from sqlalchemy.sql.compiler import DDLCompiler

PUBLIC = "PUBLIC"
PRIVILEGES = frozenset(
    {"ALL", "CONNECT", "TEMPORARY", "CREATE", "USAGE", "SELECT", "INSERT", "UPDATE", "DELETE"}
)
ROLE_ATTRIBUTES = frozenset(
    {"NOLOGIN", "NOSUPERUSER", "NOCREATEDB", "NOCREATEROLE", "NOREPLICATION", "NOBYPASSRLS"}
    | {"INHERIT", "LOGIN"}
)
ROLE_SETTINGS = frozenset(
    {
        "statement_timeout",
        "idle_in_transaction_session_timeout",
        "temp_file_limit",
        "default_transaction_read_only",
    }
)
ROLE_SETTING_VALUE = re.compile(r"[0-9A-Za-z]+")
type ObjectKind = Literal[
    "DATABASE",
    "SCHEMA",
    "TABLE",
    "ALL TABLES IN SCHEMA",
    "ALL SEQUENCES IN SCHEMA",
    "TABLES",
    "SEQUENCES",
]
DEFAULT_KINDS = frozenset({"TABLES", "SEQUENCES"})


class _Statement(ExecutableDDLElement):
    inherit_cache = False


class CreateExtension(_Statement):
    def __init__(self, name: str, schema: str) -> None:
        self.name, self.schema = name, schema


class UpdateExtension(_Statement):
    def __init__(self, name: str) -> None:
        self.name = name


class CreateRole(_Statement):
    def __init__(self, name: str) -> None:
        self.name = name


class AlterRole(_Statement):
    def __init__(self, name: str, attributes: tuple[str, ...]) -> None:
        if not attributes or not set(attributes) <= ROLE_ATTRIBUTES:
            raise ValueError("use known role attributes")
        self.name, self.attributes = name, attributes


class LimitConnections(_Statement):
    """The number of sessions that a login may have open at the same time."""

    def __init__(self, name: str, sessions: int) -> None:
        if sessions < 1:
            raise ValueError("allow at least one session")
        self.name, self.sessions = name, sessions


class AlterRoleSetting(_Statement):
    """A session setting that the server applies when the role logs in, in every database."""

    def __init__(self, name: str, setting: str, value: str) -> None:
        if setting not in ROLE_SETTINGS or not ROLE_SETTING_VALUE.fullmatch(value):
            raise ValueError("use a known role setting and a plain value")
        self.name, self.setting, self.value = name, setting, value


class ResetRoleSettings(_Statement):
    def __init__(self, name: str) -> None:
        self.name = name


class CreateDatabase(_Statement):
    """Runs outside a transaction."""

    def __init__(self, name: str, owner: str) -> None:
        self.name, self.owner = name, owner


class GrantMembership(_Statement):
    def __init__(self, group: str, member: str) -> None:
        self.group, self.member = group, member


@compiles(GrantMembership)
def _membership(element: GrantMembership, compiler: DDLCompiler, **kw: Any) -> str:
    quote = compiler.preparer.quote
    return f"GRANT {quote(element.group)} TO {quote(element.member)}"


class AlterSchemaOwner(_Statement):
    def __init__(self, schema: str, owner: str) -> None:
        self.schema, self.owner = schema, owner


class Privileges(_Statement):
    """GRANT or REVOKE fixed privileges on one object, or as an owner's default privileges."""

    def __init__(
        self,
        action: Literal["GRANT", "REVOKE"],
        privileges: tuple[str, ...],
        kind: ObjectKind,
        target: str | None,
        grantees: tuple[str, ...],
        *,
        defaults: tuple[str, str] | None = None,
        schema: str | None = None,
    ) -> None:
        if not privileges or not set(privileges) <= PRIVILEGES or not grantees:
            raise ValueError("use known privileges and at least one grantee")
        if (kind in DEFAULT_KINDS) != (defaults is not None) or (target is None) != bool(defaults):
            raise ValueError("default privileges name an owner and schema, not a target")
        self.schema = schema
        self.action, self.privileges, self.kind = action, privileges, kind
        self.object_name, self.grantees, self.defaults = target, grantees, defaults


class SetRole(_Statement):
    """SET LOCAL ROLE: the role ends with the transaction, even when a caller forgets RESET."""

    def __init__(self, role: str) -> None:
        self.role = role


class ResetRole(_Statement):
    pass


class SetConstraints(_Statement):
    """Change only explicitly named, schema-qualified constraints; never affect unrelated callers."""

    def __init__(self, schema: str, names: tuple[str, ...], *, deferred: bool) -> None:
        if not schema or not names or any(not name for name in names):
            raise ValueError("name at least one constraint in a schema")
        self.schema, self.names, self.deferred = schema, names, deferred


class DiscardPlans(_Statement):
    """Plan every cached statement of this session again, including foreign key checks."""


class LockForReview(_Statement):
    """Prevent deletion during review where FOR UPDATE is unavailable."""

    def __init__(self, table: Table) -> None:
        self.table = table


@compiles(LockForReview)
def _lock_for_review(element: LockForReview, compiler: DDLCompiler, **kw: Any) -> str:
    return f"LOCK TABLE {compiler.preparer.format_table(element.table)} IN SHARE MODE"


class LockTables(_Statement):
    """Exclude every other session, also readers and ANALYZE, until the transaction ends."""

    def __init__(self, tables: Sequence[TableClause]) -> None:
        if not tables:
            raise ValueError("name at least one table")
        self.tables = tuple(tables)


@compiles(DiscardPlans)
def _discard_plans(element: DiscardPlans, compiler: DDLCompiler, **kw: Any) -> str:
    return "DISCARD PLANS"


@compiles(LockTables)
def _lock_tables(element: LockTables, compiler: DDLCompiler, **kw: Any) -> str:
    tables = ", ".join(compiler.preparer.format_table(table) for table in element.tables)
    return f"LOCK TABLE {tables} IN ACCESS EXCLUSIVE MODE"


@compiles(CreateExtension)
def _create_extension(element: CreateExtension, compiler: DDLCompiler, **kw: Any) -> str:
    quote = compiler.preparer.quote
    return (
        f"CREATE EXTENSION IF NOT EXISTS {quote(element.name)} WITH SCHEMA {quote(element.schema)}"
    )


@compiles(UpdateExtension)
def _update_extension(element: UpdateExtension, compiler: DDLCompiler, **kw: Any) -> str:
    return f"ALTER EXTENSION {compiler.preparer.quote(element.name)} UPDATE"


@compiles(CreateRole)
def _create_role(element: CreateRole, compiler: DDLCompiler, **kw: Any) -> str:
    return f"CREATE ROLE {compiler.preparer.quote(element.name)}"


@compiles(AlterRole)
def _alter_role(element: AlterRole, compiler: DDLCompiler, **kw: Any) -> str:
    return f"ALTER ROLE {compiler.preparer.quote(element.name)} {' '.join(element.attributes)}"


@compiles(LimitConnections)
def _limit_connections(element: LimitConnections, compiler: DDLCompiler, **kw: Any) -> str:
    return f"ALTER ROLE {compiler.preparer.quote(element.name)} CONNECTION LIMIT {element.sessions}"


@compiles(AlterRoleSetting)
def _alter_role_setting(element: AlterRoleSetting, compiler: DDLCompiler, **kw: Any) -> str:
    role = compiler.preparer.quote(element.name)
    return f"ALTER ROLE {role} SET {element.setting} = '{element.value}'"


@compiles(ResetRoleSettings)
def _reset_role_settings(element: ResetRoleSettings, compiler: DDLCompiler, **kw: Any) -> str:
    return f"ALTER ROLE {compiler.preparer.quote(element.name)} RESET ALL"


@compiles(CreateDatabase)
def _create_database(element: CreateDatabase, compiler: DDLCompiler, **kw: Any) -> str:
    quote = compiler.preparer.quote
    return f"CREATE DATABASE {quote(element.name)} OWNER {quote(element.owner)}"


@compiles(AlterSchemaOwner)
def _alter_schema_owner(element: AlterSchemaOwner, compiler: DDLCompiler, **kw: Any) -> str:
    quote = compiler.preparer.quote
    return f"ALTER SCHEMA {quote(element.schema)} OWNER TO {quote(element.owner)}"


@compiles(Privileges)
def _privileges(element: Privileges, compiler: DDLCompiler, **kw: Any) -> str:
    quote = compiler.preparer.quote
    prefix = ""
    if element.defaults:
        owner, schema = element.defaults
        prefix = f"ALTER DEFAULT PRIVILEGES FOR ROLE {quote(owner)} IN SCHEMA {quote(schema)} "
    qualifier = f"{quote(element.schema)}." if element.schema else ""
    target = (
        element.kind
        if element.object_name is None
        else f"{element.kind} {qualifier}{quote(element.object_name)}"
    )
    direction = "TO" if element.action == "GRANT" else "FROM"
    grantees = ", ".join(name if name == PUBLIC else quote(name) for name in element.grantees)
    privileges = ", ".join(element.privileges)
    return f"{prefix}{element.action} {privileges} ON {target} {direction} {grantees}"


@compiles(SetRole)
def _set_role(element: SetRole, compiler: DDLCompiler, **kw: Any) -> str:
    return f"SET LOCAL ROLE {compiler.preparer.quote(element.role)}"


@compiles(ResetRole)
def _reset_role(element: ResetRole, compiler: DDLCompiler, **kw: Any) -> str:
    return "RESET ROLE"


@compiles(SetConstraints)
def _set_constraints(element: SetConstraints, compiler: DDLCompiler, **kw: Any) -> str:
    quote = compiler.preparer.quote
    names = ", ".join(quote(element.schema) + "." + quote(name) for name in element.names)
    timing = "DEFERRED" if element.deferred else "IMMEDIATE"
    return f"SET CONSTRAINTS {names} {timing}"
