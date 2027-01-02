"""The login of the BI service. It reads the analytics marts only, within limits of its role.

PostgreSQL has no row limit for a role. The Superset server configuration caps rows
(deploy/superset/superset_config.py); the role caps time, temporary disk space and sessions.
"""

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.db.catalog import PG_ROLE_SETTINGS, PG_ROLES
from kn.db.statements import AlterRoleSetting, LimitConnections, ResetRoleSettings

ANALYST = "kn_analyst"
ANALYST_SCHEMA = "analytics"
# One dashboard opens a session for each chart that it loads at the same time.
SESSIONS = 20
SETTINGS = {
    "statement_timeout": "30s",
    "idle_in_transaction_session_timeout": "60s",
    "temp_file_limit": "1GB",
    "default_transaction_read_only": "on",
}


def limit_analyst(connection: Connection) -> None:
    """Write the limits only when they differ: roles are shared by every database of the cluster."""
    if _limits(connection) == _expected():
        return
    connection.execute(LimitConnections(ANALYST, SESSIONS))
    connection.execute(ResetRoleSettings(ANALYST))
    for name, value in SETTINGS.items():
        connection.execute(AlterRoleSetting(ANALYST, name, value))


def verify_analyst_limits(connection: Connection) -> None:
    if _limits(connection) != _expected():
        raise ValueError("limits of the analyst login differ from the policy")


def _expected() -> tuple[int, set[str]]:
    return SESSIONS, {f"{name}={value}" for name, value in SETTINGS.items()}


def _limits(connection: Connection) -> tuple[int | None, set[str]]:
    role, stored = PG_ROLES.c, PG_ROLE_SETTINGS.c
    sessions = connection.scalar(sa.select(role.rolconnlimit).where(role.rolname == ANALYST))
    # A setting for one database would replace the limit there, so it counts as a difference.
    settings: sa.ScalarResult[str] = connection.scalars(
        sa.select(sa.func.unnest(stored.setconfig)).where(
            stored.setrole == sa.func.to_regrole(ANALYST)
        )
    )
    return sessions, set(settings)
