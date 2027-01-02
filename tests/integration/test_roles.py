"""KN group roles: each role is allowed what it is granted and refused outside its grants.

Every probe runs inside one transaction per test that is always rolled back, so the KN schemas are
unchanged afterwards. Probe tables carry a random name, so parallel runs never collide.
"""

import secrets
from collections.abc import Iterator
from pathlib import Path

import pytest
import sqlalchemy as sa
from psycopg import errors, sql

from kn.db.analyst import SETTINGS
from kn.db.platform import SCHEMAS as PLATFORM_SCHEMAS
from kn.db.platform import apply_platform
from kn.db.verification import verify_privileges
from kn.evidence.store import record
from tests.evidence.fixtures import claim
from tests.integration.harness import Connection

SCHEMAS = list(PLATFORM_SCHEMAS)


def _role(schema: str, kind: str) -> sql.Identifier:
    return sql.Identifier(f"kn_{schema}_{kind}")


def _as_role(connection: Connection, role: sql.Identifier, statement: sql.Composable) -> None:
    """Run one statement as a role inside a savepoint, so a refusal keeps the transaction."""
    with connection.transaction():
        connection.execute(sql.SQL("SET LOCAL ROLE {}").format(role))
        connection.execute(statement)
        connection.execute("RESET ROLE")


def _refused(connection: Connection, role: sql.Identifier, statement: sql.Composable) -> None:
    with pytest.raises(errors.InsufficientPrivilege):
        _as_role(connection, role, statement)


def _create_probe(connection: Connection, schema: str, name: str) -> sql.Identifier:
    table = sql.Identifier(schema, name)
    _as_role(
        connection,
        _role(schema, "owner"),
        sql.SQL("CREATE TABLE {} (id integer GENERATED ALWAYS AS IDENTITY, label text)").format(
            table
        ),
    )
    return table


@pytest.fixture
def probe_name() -> str:
    return f"kn_test_roles_{secrets.token_hex(4)}"


@pytest.fixture
def probe(db_connection: Connection, probe_name: str) -> Iterator[Connection]:
    """The test's connection inside a transaction that is rolled back, checked afterwards."""
    with db_connection.transaction(force_rollback=True):
        yield db_connection
    kept = db_connection.execute(
        "SELECT (SELECT count(*) FROM pg_catalog.pg_class WHERE relname LIKE %(name)s)"
        " + (SELECT count(*) FROM pg_catalog.pg_roles WHERE rolname LIKE %(name)s)",
        {"name": f"{probe_name}%"},
    ).fetchone()
    db_connection.rollback()
    assert kept == (0,), f"probe objects {probe_name}* were committed"


@pytest.mark.parametrize("schema", SCHEMAS)
def test_each_role_acts_inside_its_own_schema_and_is_refused_beyond_its_grants(
    probe: Connection, probe_name: str, schema: str
) -> None:
    owner, loader, reader = (_role(schema, kind) for kind in ("owner", "loader", "reader"))
    # Future tables start append-only under the owner defaults.
    table = _create_probe(probe, schema, probe_name)
    insert = sql.SQL("INSERT INTO {} (label) VALUES ('probe')").format(table)
    select = sql.SQL("SELECT count(*) FROM {}").format(table)
    other_table = sql.Identifier(schema, f"{probe_name}_refused")
    create_other = sql.SQL("CREATE TABLE {} (id integer)").format(other_table)

    _as_role(probe, loader, insert)
    _refused(probe, loader, sql.SQL("DELETE FROM {}").format(table))
    _as_role(probe, reader, select)

    _refused(probe, loader, create_other)
    _refused(probe, loader, sql.SQL("TRUNCATE {}").format(table))
    _refused(probe, reader, insert)
    _refused(probe, reader, create_other)
    name = sql.Identifier(probe_name)
    for role in (owner, loader, reader):
        _refused(probe, role, sql.SQL("CREATE TABLE public.{} (id integer)").format(name))
        _refused(probe, role, sql.SQL("CREATE TEMPORARY TABLE {} (id integer)").format(name))


@pytest.mark.parametrize("schema", SCHEMAS)
def test_no_role_reaches_another_schema(probe: Connection, probe_name: str, schema: str) -> None:
    other = SCHEMAS[(SCHEMAS.index(schema) + 1) % len(SCHEMAS)]
    table = _create_probe(probe, other, probe_name)

    _refused(
        probe,
        _role(schema, "owner"),
        sql.SQL("CREATE TABLE {} (id integer)").format(
            sql.Identifier(other, f"{probe_name}_refused")
        ),
    )
    _refused(
        probe,
        _role(schema, "loader"),
        sql.SQL("INSERT INTO {} (label) VALUES ('x')").format(table),
    )
    _refused(probe, _role(schema, "reader"), sql.SQL("SELECT * FROM {}").format(table))


def test_only_application_roles_can_log_in(probe: Connection) -> None:
    rows = probe.execute(
        "SELECT rolname FROM pg_catalog.pg_roles WHERE rolname ~ '^kn_' AND rolcanlogin"
    ).fetchall()

    assert sorted(rows) == [("kn_analyst",), ("kn_loader",), ("kn_reader",)]


def test_a_login_in_a_reader_group_becomes_no_other_role(
    probe: Connection, probe_name: str
) -> None:
    # SET ROLE is checked against the session user, so the probe acts as a login of the group.
    login = sql.Identifier(probe_name)
    probe.execute(sql.SQL("CREATE ROLE {} LOGIN IN ROLE kn_system_reader").format(login))

    def set_role(role: str) -> None:
        with probe.transaction():
            probe.execute(sql.SQL("SET LOCAL SESSION AUTHORIZATION {}").format(login))
            probe.execute(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(role)))
            probe.execute("RESET ROLE")
            probe.execute("RESET SESSION AUTHORIZATION")

    set_role("kn_system_reader")
    for role in ("postgres", "kn_system_owner", "kn_system_loader", "kn_space_reader"):
        with pytest.raises(errors.InsufficientPrivilege):
            set_role(role)


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE evidence.claims SET source_id = source_id",
        "DELETE FROM evidence.claims",
        "UPDATE identity.lifecycle_events SET sequence = sequence",
        "DELETE FROM evidence.human_verification_decisions",
        "INSERT INTO system.installed_contracts DEFAULT VALUES",
    ],
)
def test_existing_history_is_protected(rebuild_connection, statement):
    with pytest.raises(sa.exc.ProgrammingError) as error, rebuild_connection.begin_nested():
        schema = statement.split(".")[0].split()[-1]
        rebuild_connection.exec_driver_sql(f"SET LOCAL ROLE kn_{schema}_loader")
        rebuild_connection.exec_driver_sql(statement)
    assert isinstance(error.value.orig, errors.InsufficientPrivilege)


@pytest.mark.parametrize(
    "grant",
    [
        "GRANT UPDATE ON evidence.claims TO kn_evidence_loader",
        "GRANT UPDATE (source_id) ON evidence.claims TO kn_evidence_reader",
        "GRANT DELETE ON evidence.claims TO PUBLIC",
        "GRANT TRUNCATE ON evidence.claims TO kn_reader",
        "ALTER DEFAULT PRIVILEGES FOR ROLE kn_evidence_owner IN SCHEMA evidence GRANT DELETE ON TABLES TO kn_evidence_loader",
    ],
)
def test_verification_detects_extra_grant_and_bootstrap_removes_it(rebuild_connection, grant):
    connection = rebuild_connection
    connection.exec_driver_sql(grant)
    with pytest.raises(ValueError, match="privilege"):
        verify_privileges(connection)
    apply_platform(connection)
    verify_privileges(connection)


@pytest.mark.parametrize(
    "grant",
    [
        "GRANT kn_space_owner TO kn_system_reader",
        "GRANT pg_write_all_data TO kn_loader WITH INHERIT FALSE",
        "GRANT kn_space_reader TO kn_reader WITH ADMIN OPTION",
        "GRANT kn_space_owner TO postgres",
    ],
)
def test_unexpected_membership_fails_verification_even_after_bootstrap(rebuild_connection, grant):
    connection = rebuild_connection
    connection.exec_driver_sql(grant)
    apply_platform(connection)
    with pytest.raises(ValueError, match="membership"):
        verify_privileges(connection)


@pytest.mark.parametrize(
    "role, statement",
    [
        ("loader", "CREATE TABLE evidence.forbidden(id int)"),
        ("loader", "UPDATE evidence.claims SET source_id = source_id"),
        ("reader", "DELETE FROM evidence.claims"),
    ],
)
def test_application_login_boundaries(command_database, role, statement):
    from kn.db.connection import engine_from_env

    engine = engine_from_env(role)
    try:
        with engine.connect() as connection, connection.begin() as transaction:
            assert connection.exec_driver_sql("SELECT session_user, current_user").one() == (
                f"kn_{role}",
                f"kn_{role}",
            )
            if role == "loader":
                assert record(connection, [claim()]) > 0
            with pytest.raises(sa.exc.ProgrammingError) as error, connection.begin_nested():
                connection.exec_driver_sql(statement)
            assert isinstance(error.value.orig, errors.InsufficientPrivilege)
            transaction.rollback()
    finally:
        engine.dispose()


@pytest.fixture
def analyst_probes(command_database, probe_name: str) -> Iterator[sa.Connection]:
    """One table with a row in every schema, and a session of the real login of the BI service."""
    from kn.db.connection import engine_from_env

    admin, analyst = engine_from_env("postgres"), engine_from_env("analyst")
    try:
        with admin.begin() as connection:
            for schema in SCHEMAS:
                connection.exec_driver_sql(f"SET LOCAL ROLE kn_{schema}_owner")
                connection.exec_driver_sql(f"CREATE TABLE {schema}.{probe_name} AS SELECT 1 AS id")
                connection.exec_driver_sql("RESET ROLE")
        with analyst.connect() as connection:
            yield connection
    finally:
        with admin.begin() as connection:
            for schema in SCHEMAS:
                connection.exec_driver_sql(f"DROP TABLE IF EXISTS {schema}.{probe_name}")
        admin.dispose()
        analyst.dispose()


def test_the_analyst_login_reads_only_analytics_within_its_limits(
    analyst_probes: sa.Connection, probe_name: str
) -> None:
    connection = analyst_probes
    assert connection.exec_driver_sql(f"SELECT id FROM analytics.{probe_name}").scalar_one() == 1
    connection.rollback()
    refused = [
        f"SELECT id FROM {schema}.{probe_name}" for schema in SCHEMAS if schema != "analytics"
    ]
    # The session may switch its read-only default off; its rights still refuse a write.
    writes = [f"DELETE FROM analytics.{probe_name}", "CREATE TABLE analytics.forbidden (id int)"]
    for statement in [*refused, *writes]:
        with pytest.raises(sa.exc.ProgrammingError) as error, connection.begin():
            connection.exec_driver_sql("SET TRANSACTION READ WRITE")
            connection.exec_driver_sql(statement)
        assert isinstance(error.value.orig, errors.InsufficientPrivilege), statement
    for name, value in SETTINGS.items():
        shown = connection.exec_driver_sql(f"SHOW {name}").scalar_one()
        assert shown == {"60s": "1min"}.get(value, value), name


@pytest.mark.parametrize(
    "damage",
    [
        "ALTER ROLE kn_analyst SET statement_timeout = 0",
        "ALTER ROLE kn_analyst CONNECTION LIMIT -1",
        "GRANT kn_evidence_reader TO kn_analyst",
    ],
)
def test_changed_limits_or_rights_of_the_analyst_fail_verification(
    rebuild_connection: sa.Connection, damage: str
) -> None:
    rebuild_connection.exec_driver_sql(damage)
    with pytest.raises(ValueError, match="analyst"):
        verify_privileges(rebuild_connection)


def test_the_superset_database_is_private_and_survives_a_repeat(
    command_database, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from kn.db.bi_metadata import provision_metadata_database
    from kn.db.connection import engine_from_env

    name = f"kn_test_meta_{secrets.token_hex(4)}"
    secret = tmp_path / "password"
    secret.write_text(secrets.token_hex(16))
    monkeypatch.setenv("KN_SUPERSET_PASSWORD_FILE", str(secret))
    admin = engine_from_env("postgres")
    own = sa.create_engine(admin.url.set(username=name, password=secret.read_text(), database=name))
    try:
        provision_metadata_database(name)
        with own.begin() as connection:
            connection.exec_driver_sql("CREATE TABLE dashboards AS SELECT 7 AS id")
        provision_metadata_database(name)
        with own.begin() as connection:
            assert connection.exec_driver_sql("SELECT id FROM dashboards").scalar_one() == 7
        allowed = sa.text("SELECT has_database_privilege(:login, :database, 'CONNECT')")
        with admin.connect() as connection:
            for login, database in (("kn_analyst", name), (name, admin.url.database)):
                values = {"login": login, "database": database}
                assert connection.execute(allowed, values).scalar_one() is False, values
    finally:
        own.dispose()
        with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            connection.exec_driver_sql(f"DROP DATABASE IF EXISTS {name}")
            connection.exec_driver_sql(f"DROP ROLE IF EXISTS {name}")
        admin.dispose()


@pytest.mark.parametrize(
    ("damage", "message"),
    [
        ("ALTER SCHEMA public OWNER TO kn_loader", "owner"),
        ("ALTER SCHEMA space OWNER TO kn_space_loader", "owner"),
        ("ALTER ROLE kn_reader CREATEDB", "unsafe"),
        ("GRANT SELECT ON evidence.claims TO kn_evidence_reader WITH GRANT OPTION", "grant option"),
        ("GRANT CREATE ON SCHEMA public TO kn_reader", "privilege"),
        ("REVOKE SELECT ON evidence.claims FROM kn_evidence_reader", "privilege"),
    ],
)
def test_owner_attributes_and_privileges_are_verified(rebuild_connection, damage, message):
    rebuild_connection.exec_driver_sql(damage)
    with pytest.raises(ValueError, match=message):
        verify_privileges(rebuild_connection)


def test_only_loader_can_take_the_identity_writer_lock(rebuild_connection):
    connection = rebuild_connection
    call = "SELECT identity.lock_lifecycle_events()"
    with pytest.raises(sa.exc.ProgrammingError) as error, connection.begin_nested():
        connection.exec_driver_sql("SET LOCAL ROLE kn_reader")
        connection.exec_driver_sql(call)
    assert isinstance(error.value.orig, errors.InsufficientPrivilege)
    connection.exec_driver_sql("SET LOCAL ROLE kn_loader")
    connection.exec_driver_sql(call)
    assert connection.exec_driver_sql(
        "SELECT granted FROM pg_locks WHERE pid = pg_backend_pid() "
        "AND relation = 'identity.lifecycle_events'::regclass AND mode = 'ShareRowExclusiveLock'"
    ).scalar_one()
