"""Generated SQL executes directly on scratch PostGIS schemas and enforces intent."""

from dataclasses import replace
from pathlib import Path

import psycopg
import pytest
from psycopg import sql

from kn.contracts import load_contract
from kn.contracts.ddl import postgresql_ddl
from kn.domains.space.satcom import SATCOM_CONTRACT
from tests.contracts.key_fixture import column, content, document
from tests.contracts.key_fixture import load as load_keys
from tests.contracts.test_compiler import compiler_document, reference_catalog, write_document
from tests.integration.harness import IntegrationDatabase, ScratchSchemas


def test_generated_ddl_applies_complete_satcom_model(
    integration_database: IntegrationDatabase, scratch_schemas: ScratchSchemas
) -> None:
    schema = scratch_schemas.schema("compiled_satcom")
    contract = replace(load_contract(SATCOM_CONTRACT), schema=schema)
    with integration_database.connect() as connection:
        connection.execute(postgresql_ddl(contract))
        rows = connection.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = %s", [schema]
        ).fetchall()
        assert {row[0] for row in rows} == {table.name for table in contract.tables}
        # Unicode literals in generated ASCII SQL preserve original comments and enum checks.
        expected = next(
            field
            for table in contract.tables
            for field in table.fields
            if not field.description.isascii()
        )
        description = connection.execute(
            "SELECT col_description(c.oid, a.attnum) FROM pg_class c "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "JOIN pg_attribute a ON a.attrelid = c.oid "
            "WHERE n.nspname = %s AND a.attname = %s AND col_description(c.oid, a.attnum) = %s",
            [schema, expected.name, expected.description],
        ).fetchone()
        assert description == (expected.description,)


def test_generated_geometry_checks_comments_and_indexes(
    tmp_path: Path, integration_database: IntegrationDatabase, scratch_schemas: ScratchSchemas
) -> None:
    schema = scratch_schemas.schema("compiled_geometry")
    data = compiler_document()
    contract = replace(
        load_contract(write_document(tmp_path, data), references=reference_catalog(tmp_path)),
        schema=schema,
    )
    ddl = postgresql_ddl(contract)
    with integration_database.connect() as connection:
        connection.execute(ddl)
        insert = sql.SQL(
            'INSERT INTO {}."select" (id, coverage) VALUES (%s, ST_GeomFromText(%s, %s))'
        ).format(sql.Identifier(schema))
        connection.execute(insert, [1, "POLYGON((0 0,0 1,1 1,0 0))", 4326])
        for wkt, srid in [
            ("POLYGON EMPTY", 4326),
            ("POLYGON((0 0,1 1,0 1,1 0,0 0))", 4326),
            ("POINT(0 0)", 4326),
            ("POLYGON((0 0,0 1,1 1,0 0))", 3857),
        ]:
            with pytest.raises(psycopg.Error), connection.transaction():
                connection.execute(insert, [2, wkt, srid])
        indexes = connection.execute(
            "SELECT indexdef FROM pg_indexes WHERE schemaname = %s AND indexname = 'coverage_idx'",
            [schema],
        ).fetchone()
        assert indexes is not None and "USING gist" in indexes[0]
        comment = connection.execute(
            "SELECT obj_description(c.oid) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = %s AND c.relname = 'select'",
            [schema],
        ).fetchone()
        assert comment == (data["schema"][0]["description"],)


def test_generated_partition_parent_accepts_reviewed_partition(
    tmp_path: Path, integration_database: IntegrationDatabase, scratch_schemas: ScratchSchemas
) -> None:
    data = compiler_document()
    table = data["schema"][0]
    table["customProperties"] = [
        {"property": "kn.partition", "value": {"strategy": "range", "fields": ["id"]}}
    ]
    table["properties"] = table["properties"][:1]
    schema = scratch_schemas.schema("compiled_partition")
    contract = replace(load_contract(write_document(tmp_path, data)), schema=schema)
    with integration_database.connect() as connection:
        connection.execute(postgresql_ddl(contract))
        connection.execute(
            sql.SQL(
                'CREATE TABLE {}.part PARTITION OF {}."select" FOR VALUES FROM (0) TO (10)'
            ).format(sql.Identifier(schema), sql.Identifier(schema))
        )
        connection.execute(
            sql.SQL('INSERT INTO {}."select" (id) VALUES (1)').format(sql.Identifier(schema))
        )
        assert connection.execute(
            sql.SQL("SELECT id FROM {}.part").format(sql.Identifier(schema))
        ).fetchone() == (1,)


CLAIM = "2110f1d2-c3b4-8a59-8877-665544332211"
EVIDENCE = "2100f1d2-c3b4-8a59-8877-665544332211"
STAGED = "2000f1d2-c3b4-8a59-8877-665544332211"
ARCHIVE = "3f0c8a52-9d41-5c1e-8b7a-2f6d4e5c9a10"
OPAQUE = "0197a3c0-1111-7abc-9def-0123456789ab"
DIGEST = b"\xab" * 32


def _other_variant(value: str) -> str:
    """The same bits with the variant of another UUID layout, for which PostgreSQL has no version."""
    return f"{value[:19]}c{value[20:]}"


def test_generated_key_checks_are_definite_for_every_value(
    tmp_path: Path, integration_database: IntegrationDatabase, scratch_schemas: ScratchSchemas
) -> None:
    """A check that is unknown would accept the row, so each refusal here must be a false one."""
    schema = scratch_schemas.schema("compiled_keys")
    contract = replace(load_keys(tmp_path, document()), schema=schema)
    evidence = sql.SQL("INSERT INTO {}.evidence_records VALUES (%s, %s, %s)").format(
        sql.Identifier(schema)
    )
    claims = sql.SQL(
        "INSERT INTO {}.claims (claim_key, evidence_id, supersedes, kn_id, previous)"
        " VALUES (%s, %s, %s, %s, %s)"
    ).format(sql.Identifier(schema))
    with integration_database.connect() as connection:
        connection.execute(postgresql_ddl(contract))
        version = connection.execute(
            "SELECT uuid_extract_version(%s::uuid)", [_other_variant(EVIDENCE)]
        ).fetchone()
        assert version == (None,)
        for row in (
            (_other_variant(EVIDENCE), ARCHIVE, DIGEST),
            (CLAIM, ARCHIVE, DIGEST),
            (OPAQUE, ARCHIVE, DIGEST),
            (EVIDENCE, _other_variant(ARCHIVE), DIGEST),
            (EVIDENCE, OPAQUE, DIGEST),
            (EVIDENCE, CLAIM, DIGEST),
            (EVIDENCE, ARCHIVE, DIGEST[:31]),
            (EVIDENCE, ARCHIVE, DIGEST + b"\0"),
        ):
            with pytest.raises(psycopg.errors.CheckViolation), connection.transaction():
                connection.execute(evidence, row)
        for row in ((EVIDENCE, None, DIGEST), (EVIDENCE, ARCHIVE, None)):
            with pytest.raises(psycopg.errors.NotNullViolation), connection.transaction():
                connection.execute(evidence, row)
        connection.execute(evidence, (EVIDENCE, STAGED, DIGEST))
        connection.execute(evidence, (EVIDENCE[:-1] + "2", ARCHIVE, DIGEST))
        for optional in (
            (_other_variant(CLAIM), None, None),
            (None, _other_variant(OPAQUE), None),
            (None, ARCHIVE, None),
            (None, None, DIGEST[:31]),
        ):
            with pytest.raises(psycopg.errors.CheckViolation), connection.transaction():
                connection.execute(claims, (CLAIM, EVIDENCE, *optional))
        connection.execute(claims, (CLAIM, EVIDENCE, None, None, None))
        connection.execute(claims, (CLAIM[:-1] + "2", EVIDENCE, CLAIM, OPAQUE, DIGEST))
        with pytest.raises(psycopg.errors.ForeignKeyViolation), connection.transaction():
            connection.execute(claims, (CLAIM[:-1] + "3", EVIDENCE[:-1] + "9", None, None, None))
            connection.execute("SET CONSTRAINTS ALL IMMEDIATE")


def test_a_generated_unique_key_arbitrates_on_conflict(
    tmp_path: Path, integration_database: IntegrationDatabase, scratch_schemas: ScratchSchemas
) -> None:
    schema = scratch_schemas.schema("compiled_unique_key")
    keys = [
        column("row_no", logical="integer", primary=True),
        column("relation_key", content("relation"), physical="uuid", required=True),
    ]
    contract = replace(load_keys(tmp_path, document(relation_assertions=keys)), schema=schema)
    insert = sql.SQL(
        "INSERT INTO {}.relation_assertions VALUES (%s, %s)"
        " ON CONFLICT (relation_key) DO NOTHING RETURNING row_no"
    ).format(sql.Identifier(schema))
    relation = "2150f1d2-c3b4-8a59-8877-665544332211"
    with integration_database.connect() as connection:
        connection.execute(postgresql_ddl(contract))
        assert connection.execute(insert, [1, relation]).fetchone() == (1,)
        assert connection.execute(insert, [2, relation]).fetchone() is None
