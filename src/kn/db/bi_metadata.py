"""The metadata database of Superset: its own database and login beside `kn` on the same server.

It holds dashboards, users and saved queries, so a repeat never replaces an existing database.
"""

import sqlalchemy as sa

from kn.db.catalog import PG_DATABASE, PG_ROLES
from kn.db.connection import engine_from_env, login_password, set_passwords
from kn.db.platform import ROLE_ATTRIBUTES
from kn.db.statements import PUBLIC, AlterRole, CreateDatabase, CreateRole, Privileges

# The login has the name of its database. It is in no KN role and cannot connect to `kn`.
METADATA_DATABASE = "superset"


def provision_metadata_database(name: str = METADATA_DATABASE) -> None:
    secret = login_password("superset")
    engine = engine_from_env("postgres")
    try:
        # CREATE DATABASE runs outside a transaction. Each step can run again after a stop.
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            role = sa.select(PG_ROLES.c.rolname).where(PG_ROLES.c.rolname == name)
            if connection.scalar(role) is None:
                connection.execute(CreateRole(name))
            connection.execute(AlterRole(name, ("LOGIN", *ROLE_ATTRIBUTES)))
            set_passwords(connection, {name: secret})
            database = sa.select(PG_DATABASE.c.datname).where(PG_DATABASE.c.datname == name)
            if connection.scalar(database) is None:
                connection.execute(CreateDatabase(name, name))
            connection.execute(Privileges("REVOKE", ("ALL",), "DATABASE", name, (PUBLIC,)))
    finally:
        engine.dispose()
