"""Typed platform statements quote names and accept only known keywords."""

from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from kn.db.statements import (
    PUBLIC,
    AlterRole,
    CreateRole,
    DiscardPlans,
    LockTables,
    Privileges,
    SetConstraints,
    SetRole,
)


def sql(statement: object) -> str:
    return str(statement.compile(dialect=postgresql.dialect()))  # type: ignore[attr-defined]


def test_names_are_quoted_by_the_dialect_not_by_string_assembly() -> None:
    assert sql(CreateRole("kn_space_owner")) == "CREATE ROLE kn_space_owner"
    assert sql(CreateRole('odd"name')) == 'CREATE ROLE "odd""name"'
    assert sql(SetRole("Mixed")) == 'SET LOCAL ROLE "Mixed"'
    grant = Privileges("GRANT", ("CONNECT",), "DATABASE", "kn test", (PUBLIC, "kn_a"))
    assert sql(grant) == 'GRANT CONNECT ON DATABASE "kn test" TO PUBLIC, kn_a'


def test_default_privileges_name_their_owner_and_schema() -> None:
    statement = Privileges(
        "GRANT", ("SELECT",), "TABLES", None, ("kn_space_reader",), defaults=("o", "space")
    )
    assert sql(statement) == (
        "ALTER DEFAULT PRIVILEGES FOR ROLE o IN SCHEMA space GRANT SELECT ON TABLES TO "
        "kn_space_reader"
    )


@pytest.mark.parametrize(
    "build",
    [
        lambda: Privileges("GRANT", ("SELECT; DROP",), "SCHEMA", "s", ("r",)),
        lambda: Privileges("GRANT", ("SELECT",), "SCHEMA", "s", ()),
        lambda: Privileges("GRANT", ("SELECT",), "TABLES", "s", ("r",)),
        lambda: Privileges("GRANT", ("SELECT",), "SCHEMA", None, ("r",), defaults=("o", "s")),
        lambda: AlterRole("r", ("SUPERUSER",)),
    ],
)
def test_unknown_keywords_and_inconsistent_targets_are_refused(build: object) -> None:
    with pytest.raises(ValueError):
        build()  # type: ignore[operator]


def test_production_code_sends_no_sql_strings_to_the_database() -> None:
    """Schema, migration, policy, and catalog statements are SQLAlchemy or Alembic constructs."""
    root = Path(__file__).resolve().parents[2] / "src" / "kn"
    forbidden = ("sa.text(", "sqlalchemy.text(", "sa.DDL(", "exec_driver_sql(", 'op.execute("')
    offenders = [
        f"{path.relative_to(root)}: {marker}"
        for path in sorted(root.rglob("*.py"))
        for marker in forbidden
        if marker in path.read_text(encoding="utf-8")
    ]
    assert offenders == []


def test_production_code_opens_database_sessions_in_one_module() -> None:
    """`engine_from_env` sets the time zone of each session; another engine would skip it."""
    root = Path(__file__).resolve().parents[2] / "src" / "kn"
    openers = (
        "create_engine",
        "create_async_engine",
        "engine_from_config",
        "import psycopg",
        "from psycopg",
    )
    modules = {
        str(path.relative_to(root))
        for path in root.rglob("*.py")
        if any(opener in path.read_text(encoding="utf-8") for opener in openers)
    }
    assert modules == {"db/connection.py"}


def test_plans_are_discarded_without_other_session_state() -> None:
    assert sql(DiscardPlans()) == "DISCARD PLANS"


def test_tables_are_locked_together_and_quoted() -> None:
    tables = [sa.table("objects", schema="identity"), sa.table('odd"name', schema="Mixed")]
    assert sql(LockTables(tables)) == (
        'LOCK TABLE identity.objects, "Mixed"."odd""name" IN ACCESS EXCLUSIVE MODE'
    )
    with pytest.raises(ValueError):
        LockTables([])


def test_constraint_timing_is_qualified_and_quotes_identifiers() -> None:
    assert sql(SetConstraints("semantic", ("fk_parent",), deferred=False)) == (
        "SET CONSTRAINTS semantic.fk_parent IMMEDIATE"
    )
    assert sql(SetConstraints('odd"schema', ('odd"constraint', "Other"), deferred=True)) == (
        'SET CONSTRAINTS "odd""schema"."odd""constraint", "odd""schema"."Other" DEFERRED'
    )
    with pytest.raises(ValueError):
        SetConstraints("semantic", (), deferred=False)
