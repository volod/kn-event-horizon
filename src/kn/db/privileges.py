"""Read the complete grant lists as a reader, including grants to other roles and PUBLIC."""

from collections import defaultdict
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.db import event_lock
from kn.db.access import APPEND, READ, SEQUENCE, table_rights
from kn.db.analyst import verify_analyst_limits
from kn.db.catalog import (
    PG_ATTRIBUTE,
    PG_CLASS,
    PG_DATABASE,
    PG_DEFAULT,
    PG_NAMESPACE,
    PG_PROC,
    PG_ROLES,
    TABLE_KINDS,
    UNSAFE_ROLE_ATTRIBUTES,
)
from kn.db.platform import (
    ALL_LOGINS,
    LOGINS,
    ROLE_KINDS,
    SCHEMAS,
    expected_memberships,
    memberships,
    role_name,
)

type Grants = dict[str, set[str]]


def verify_privileges(connection: Connection) -> None:
    """No role switching, probe DDL, or scan of application data is needed."""
    _roles(connection)
    _database(connection)
    _schemas(connection)
    _relations(connection)
    _defaults(connection)
    _event_lock(connection)


def _roles(connection: Connection) -> None:
    groups = {role_name(schema, kind) for schema in SCHEMAS for kind in ROLE_KINDS}
    expected = {**dict.fromkeys(groups, False), **dict.fromkeys(ALL_LOGINS, True)}
    roles = PG_ROLES.c
    query = sa.select(roles.rolname, roles.rolcanlogin).where(
        roles.rolname.in_(expected),
        roles.rolinherit,
        *(~column for column in UNSAFE_ROLE_ATTRIBUTES),
    )
    if dict(connection.execute(query).all()) != expected:
        raise ValueError("unsafe or missing database role")
    wanted = {(group, member, False, True, True) for group, member in expected_memberships()}
    drift = memberships(connection) ^ wanted
    if drift:
        group, member, *_ = min(drift)
        raise ValueError(f"role membership mismatch: {group} to {member}")
    verify_analyst_limits(connection)


def _acl(column: sa.ColumnElement[Any]) -> sa.TableValuedAlias:
    return sa.func.aclexplode(column).table_valued("grantee", "privilege_type", "is_grantable")


def _collect(
    connection: Connection, query: sa.Select[Any], acl: sa.TableValuedAlias
) -> dict[tuple[str, ...], Grants]:
    """Group ACL entries by object, ignoring only the object's own privileges."""
    rows = connection.execute(
        query.add_columns(
            sa.func.pg_get_userbyid(acl.c.grantee), acl.c.privilege_type, acl.c.is_grantable
        )
    )
    result: dict[tuple[str, ...], Grants] = {}
    for *identity, owner, grantee, privilege, grantable in rows:
        rights = result.setdefault((*map(str, identity), str(owner)), defaultdict(set))
        if grantee is not None and grantee != owner:
            if grantable:
                raise ValueError(f"unexpected grant option privilege: {identity}")
            rights[str(grantee)].add(str(privilege))
    return result


def _database(connection: Connection) -> None:
    db = PG_DATABASE.c
    acl = _acl(db.datacl)
    query = (
        sa.select(db.datname, sa.func.pg_get_userbyid(db.datdba))
        .select_from(PG_DATABASE.outerjoin(acl, sa.true()))
        .where(db.datname == sa.func.current_database())
    )
    expected = {role_name(schema, kind): {"CONNECT"} for schema in SCHEMAS for kind in ROLE_KINDS}
    for (_, owner), grants in _collect(connection, query, acl).items():
        if owner != "postgres":
            raise ValueError("database owner mismatch")
        if grants != expected:
            raise ValueError("database privilege mismatch")


def _schemas(connection: Connection) -> None:
    ns = PG_NAMESPACE.c
    owner = sa.func.pg_get_userbyid(ns.nspowner)
    acl = _acl(ns.nspacl)
    query = (
        sa.select(ns.nspname, owner)
        .select_from(PG_NAMESPACE.outerjoin(acl, sa.true()))
        .where(ns.nspname.in_((*SCHEMAS, "public")))
    )
    for (schema, actual_owner), grants in _collect(connection, query, acl).items():
        if schema == "public":
            _public(actual_owner, grants)
            continue
        if actual_owner != role_name(schema, "owner"):
            raise ValueError(f"schema owner mismatch: {schema}")
        if grants != {role_name(schema, kind): {"USAGE"} for kind in LOGINS.values()}:
            raise ValueError(f"schema privilege mismatch: {schema}")


def _public(owner: str, grants: Grants) -> None:
    if owner != "pg_database_owner":
        raise ValueError("public schema owner mismatch")
    if any("CREATE" in rights for rights in grants.values()):
        raise ValueError("privilege mismatch: CREATE public")


def _expected(schema: str, loader: tuple[str, ...], *, sequence: bool) -> Grants:
    rights = {role_name(schema, "loader"): set(loader)}
    if not sequence:
        rights[role_name(schema, "reader")] = set(READ)
    return rights


def _relations(connection: Connection) -> None:
    rel, ns = PG_CLASS.c, PG_NAMESPACE.c
    owner = sa.func.pg_get_userbyid(rel.relowner)
    acl = _acl(rel.relacl)
    objects = PG_CLASS.join(PG_NAMESPACE, rel.relnamespace == ns.oid)
    query = (
        sa.select(ns.nspname, rel.relname, rel.relkind, owner)
        .select_from(objects.outerjoin(acl, sa.true()))
        .where(ns.nspname.in_(SCHEMAS), rel.relkind.in_((*TABLE_KINDS, "S")))
    )
    for (schema, name, kind, actual_owner), grants in _collect(connection, query, acl).items():
        loader = SEQUENCE if kind == "S" else table_rights(schema, name)
        if actual_owner != role_name(schema, "owner") or grants != _expected(
            schema, loader, sequence=kind == "S"
        ):
            raise ValueError(f"relation privilege mismatch: {schema}.{name}")
    column = PG_ATTRIBUTE.c
    extra = connection.execute(
        sa.select(ns.nspname, rel.relname, column.attname)
        .select_from(objects.join(PG_ATTRIBUTE, rel.oid == column.attrelid))
        .where(
            ns.nspname.in_(SCHEMAS),
            column.attacl.is_not(None),
            sa.func.cardinality(column.attacl) > 0,
        )
        .limit(1)
    ).first()
    if extra:
        raise ValueError(f"column privilege mismatch: {extra}")


def _defaults(connection: Connection) -> None:
    default = PG_DEFAULT.c
    ns = PG_NAMESPACE.c
    owner = sa.func.pg_get_userbyid(default.defaclrole)
    acl = _acl(default.defaclacl)
    query = (
        sa.select(ns.nspname, default.defaclobjtype, owner)
        .select_from(
            PG_DEFAULT.outerjoin(PG_NAMESPACE, ns.oid == default.defaclnamespace).outerjoin(
                acl, sa.true()
            )
        )
        .where(
            default.defaclobjtype.in_(("r", "S")),
            ns.nspname.in_(SCHEMAS) | owner.in_([role_name(s, "owner") for s in SCHEMAS]),
        )
    )
    expected = {
        (schema, kind, role_name(schema, "owner")): _expected(schema, loader, sequence=kind == "S")
        for schema in SCHEMAS
        for kind, loader in (("r", APPEND), ("S", SEQUENCE))
    }
    if _collect(connection, query, acl) != expected:
        raise ValueError("default privilege mismatch")


def _event_lock(connection: Connection) -> None:
    proc = PG_PROC.c
    acl = _acl(proc.proacl)
    query = (
        sa.select(sa.func.pg_get_userbyid(proc.proowner))
        .select_from(PG_PROC.outerjoin(acl, sa.true()))
        .where(proc.oid == sa.func.to_regprocedure(event_lock.FUNCTION), proc.prosecdef)
    )
    expected = {(event_lock.OWNER,): {event_lock.LOADER: {"EXECUTE"}}}
    if _collect(connection, query, acl) != expected:
        raise ValueError("identity lock privilege mismatch")
