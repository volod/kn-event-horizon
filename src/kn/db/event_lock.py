"""Let the identity writer lock its append-only journal without maintenance or mutation grants."""

from typing import Any, Literal

import sqlalchemy as sa
from sqlalchemy.engine import Connection
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.schema import ExecutableDDLElement
from sqlalchemy.sql.compiler import DDLCompiler

from kn.db.statements import ResetRole, SetRole

FUNCTION = "identity.lock_lifecycle_events()"
OWNER = "kn_identity_owner"
LOADER = "kn_identity_loader"


class EventLockDDL(ExecutableDDLElement):
    inherit_cache = False

    def __init__(self, action: Literal["create", "restrict", "grant", "drop"]) -> None:
        self.action = action


@compiles(EventLockDDL)
def _statement(element: EventLockDDL, compiler: DDLCompiler, **kw: Any) -> str:
    if element.action == "drop":
        return f"DROP FUNCTION IF EXISTS {FUNCTION}"
    if element.action == "restrict":
        return f"REVOKE ALL ON FUNCTION {FUNCTION} FROM PUBLIC"
    if element.action == "grant":
        return f"GRANT EXECUTE ON FUNCTION {FUNCTION} TO {LOADER}"
    return f"""
        CREATE OR REPLACE FUNCTION {FUNCTION} RETURNS void
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        BEGIN
            LOCK TABLE identity.lifecycle_events IN SHARE ROW EXCLUSIVE MODE;
        END;
        $$
    """


def install_event_lock(connection: Connection) -> None:
    # The schema owner can lock this table. The function takes no input and all names are fixed.
    connection.execute(SetRole(OWNER))
    connection.execute(EventLockDDL("create"))
    connection.execute(EventLockDDL("restrict"))
    connection.execute(EventLockDDL("grant"))
    connection.execute(ResetRole())


def lock_events(connection: Connection) -> None:
    connection.execute(sa.select(sa.func.identity.lock_lifecycle_events()))
