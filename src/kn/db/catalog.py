"""The PostgreSQL system catalogs that governance reads, as SQLAlchemy Core tables."""

import sqlalchemy as sa

CATALOG_SCHEMA = "pg_catalog"
PG_ROLES = sa.table(
    "pg_roles",
    sa.column("rolname"),
    sa.column("rolcanlogin"),
    sa.column("rolsuper"),
    sa.column("rolcreatedb"),
    sa.column("rolcreaterole"),
    sa.column("rolreplication"),
    sa.column("rolbypassrls"),
    sa.column("rolinherit"),
    sa.column("rolconnlimit"),
    schema=CATALOG_SCHEMA,
)
PG_ROLE_SETTINGS = sa.table(
    "pg_db_role_setting",
    sa.column("setdatabase"),
    sa.column("setrole"),
    sa.column("setconfig"),
    schema=CATALOG_SCHEMA,
)
PG_NAMESPACE = sa.table(
    "pg_namespace",
    sa.column("oid"),
    sa.column("nspname"),
    sa.column("nspowner"),
    sa.column("nspacl"),
    schema=CATALOG_SCHEMA,
)
PG_CLASS = sa.table(
    "pg_class",
    sa.column("oid"),
    sa.column("relowner"),
    sa.column("relacl"),
    sa.column("relname"),
    sa.column("relnamespace"),
    sa.column("relkind"),
    sa.column("relispartition"),
    schema=CATALOG_SCHEMA,
)
# Ordinary and partitioned tables; views, sequences and indexes are other relation kinds.
TABLE_KINDS = ("r", "p")
PG_EXTENSION = sa.table(
    "pg_extension", sa.column("extname"), sa.column("extversion"), schema=CATALOG_SCHEMA
)
PG_ATTRIBUTE = sa.table(
    "pg_attribute",
    sa.column("attacl"),
    sa.column("attrelid"),
    sa.column("attname"),
    sa.column("atttypid"),
    sa.column("atttypmod"),
    sa.column("attisdropped"),
    schema=CATALOG_SCHEMA,
)
# Role attributes that every KN role must have switched off.
UNSAFE_ROLE_ATTRIBUTES = (
    PG_ROLES.c.rolsuper,
    PG_ROLES.c.rolcreatedb,
    PG_ROLES.c.rolcreaterole,
    PG_ROLES.c.rolreplication,
    PG_ROLES.c.rolbypassrls,
)

PG_MEMBERS = sa.table(
    "pg_auth_members",
    sa.column("roleid"),
    sa.column("member"),
    sa.column("admin_option"),
    sa.column("inherit_option"),
    sa.column("set_option"),
    schema=CATALOG_SCHEMA,
)
PG_DEFAULT = sa.table(
    "pg_default_acl",
    sa.column("defaclrole"),
    sa.column("defaclnamespace"),
    sa.column("defaclobjtype"),
    sa.column("defaclacl"),
    schema=CATALOG_SCHEMA,
)
PG_DATABASE = sa.table(
    "pg_database",
    sa.column("datname"),
    sa.column("datdba"),
    sa.column("datacl"),
    schema=CATALOG_SCHEMA,
)
PG_PROC = sa.table(
    "pg_proc",
    sa.column("oid"),
    sa.column("proowner"),
    sa.column("proacl"),
    sa.column("prosecdef"),
    schema=CATALOG_SCHEMA,
)
