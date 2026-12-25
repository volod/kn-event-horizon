"""Rebuild for tests: empty the KN schemas instead of recreating them when they are intact.

A development rebuild drops, recreates and verifies about 145 tables, which takes most of the time
of the database tests. When a fingerprint of the catalog equals the one that this process took after
a full, verified rebuild, the schemas already are what the rebuild would create, so their tables are
emptied. Every other step of the rebuild runs as usual. The full rebuild runs:

- for the first rebuild of a process, whose verified result gives the fingerprint;
- when the schemas are missing or differ in any way that the fingerprint reads;
- for other contracts than the installed ones, or when a test replaced a step of the rebuild;
- in tests marked `full_rebuild`, which test the rebuild itself.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts import Contract
from kn.contracts.registry import MARKER_TABLE, marker_table
from kn.db import rebuild as module
from kn.db.platform import MIGRATION_SCHEMA, SCHEMAS, VERSION_TABLE

FULL_REBUILD_MARKER = "full_rebuild"
# The steps that a fast rebuild leaves out, as production defines them.
_STEPS = ("_drop_schemas", "upgrade", "verify", "verify_compiled_catalog")
_PRODUCTION = {name: getattr(module, name) for name in _STEPS}
_PLATFORM = module.apply_platform
_RECREATE = module._recreate_schemas
_VERIFY = module._verify_schemas
# The two tables that the upgrade fills: they describe the schemas and stay with them.
MARKERS = [MARKER_TABLE, VERSION_TABLE]

# Everything in the KN schemas that the rebuild creates: owners, privileges, columns, defaults,
# constraints, indexes, triggers with their state, functions, views, comments, and the installed
# contracts. Object IDs are left out because they differ between equal databases.
FINGERPRINT = sa.text(
    """
WITH spaces AS (
    SELECT oid, nspname, nspowner, nspacl FROM pg_catalog.pg_namespace WHERE nspname = ANY(:schemas)
), relations AS (
    SELECT c.oid, s.nspname || '.' || c.relname AS name, c.relkind::text AS kind, c.relowner,
        c.relacl, c.relrowsecurity, c.reloptions
    FROM pg_catalog.pg_class c JOIN spaces s ON s.oid = c.relnamespace
), facts AS (
    SELECT concat_ws('|', 'schema', nspname, nspowner, nspacl) AS fact FROM spaces
    UNION ALL SELECT concat_ws('|', 'relation', name, kind, relowner, relacl, relrowsecurity,
        reloptions) FROM relations
    UNION ALL SELECT concat_ws('|', 'column', name, attnum, attname,
        format_type(atttypid, atttypmod), attnotnull, attidentity, attgenerated, attcollation, attacl,
        pg_get_expr(d.adbin, d.adrelid))
        FROM relations r JOIN pg_catalog.pg_attribute a ON a.attrelid = r.oid AND a.attnum > 0
        LEFT JOIN pg_catalog.pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum
    UNION ALL SELECT concat_ws('|', 'constraint', name, conname, convalidated,
        pg_get_constraintdef(c.oid))
        FROM relations r JOIN pg_catalog.pg_constraint c ON c.conrelid = r.oid
    UNION ALL SELECT concat_ws('|', 'index', name, pg_get_indexdef(i.indexrelid), indisvalid)
        FROM relations r JOIN pg_catalog.pg_index i ON i.indrelid = r.oid
    UNION ALL SELECT concat_ws('|', 'trigger', name, tgenabled, pg_get_triggerdef(t.oid))
        FROM relations r JOIN pg_catalog.pg_trigger t ON t.tgrelid = r.oid AND NOT tgisinternal
    UNION ALL SELECT concat_ws('|', 'triggers', name, tgenabled, count(*))
        FROM relations r JOIN pg_catalog.pg_trigger t ON t.tgrelid = r.oid GROUP BY name, tgenabled
    UNION ALL SELECT concat_ws('|', 'policy', name, polname, polcmd, polroles)
        FROM relations r JOIN pg_catalog.pg_policy p ON p.polrelid = r.oid
    UNION ALL SELECT concat_ws('|', 'function', p.proname, p.proowner, p.proacl,
        CASE WHEN p.prokind IN ('f', 'p') THEN pg_get_functiondef(p.oid) END)
        FROM pg_catalog.pg_proc p JOIN spaces s ON s.oid = p.pronamespace
    UNION ALL SELECT concat_ws('|', 'view', name, pg_get_viewdef(r.oid))
        FROM relations r WHERE kind IN ('v', 'm')
    UNION ALL SELECT concat_ws('|', 'comment', name, objsubid, description)
        FROM relations r JOIN pg_catalog.pg_description d
        ON d.objoid = r.oid AND d.classoid = 'pg_catalog.pg_class'::regclass
    UNION ALL SELECT concat_ws('|', 'dependent', c.oid::regclass)
        FROM relations r JOIN pg_catalog.pg_depend d ON d.refobjid = r.oid
            AND d.refclassid = 'pg_catalog.pg_class'::regclass
        JOIN pg_catalog.pg_rewrite w ON w.oid = d.objid
            AND d.classid = 'pg_catalog.pg_rewrite'::regclass
        JOIN pg_catalog.pg_class c ON c.oid = w.ev_class
        WHERE c.oid NOT IN (SELECT oid FROM relations)
)
SELECT md5(string_agg(fact, E'\\n' ORDER BY fact COLLATE "C")) FROM facts
"""
)
_TABLES = sa.text(
    """
SELECT format('%I.%I', n.nspname, c.relname)
FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
WHERE c.relkind IN ('r', 'p') AND n.nspname = ANY(:schemas)
    AND NOT (n.nspname = :system AND c.relname = ANY(:markers))
ORDER BY 1
"""
)


def fingerprint(connection: Connection) -> str | None:
    """A digest of the catalog of every KN schema, or None when there is none."""
    value = connection.scalar(FINGERPRINT, {"schemas": list(SCHEMAS)})
    return None if value is None else str(value)


def _installed(connection: Connection, deployed: Sequence[Contract]) -> bool:
    marker = marker_table()
    if connection.scalar(sa.select(sa.func.to_regclass(marker.fullname))) is None:
        return False
    rows = connection.execute(sa.select(marker.c.contract_id, marker.c.version, marker.c.digest))
    return {tuple(row) for row in rows} == {
        (contract.contract_id, contract.version, contract.digest) for contract in deployed
    }


def _untouched() -> bool:
    """No test replaced a step that the fast rebuild leaves out."""
    return all(getattr(module, name) is step for name, step in _PRODUCTION.items())


@dataclass
class FastRebuild:
    """The two replaced steps of the rebuild, and what this process verified."""

    verified: str | None = None
    counts: dict[str, int] = field(default_factory=lambda: {"fast": 0, "full": 0})
    _emptied: bool = False

    def intact(self, connection: Connection, deployed: Sequence[Contract]) -> bool:
        """Whether the schemas are those that this process verified, so emptying them is enough."""
        return (
            self.verified is not None
            and _untouched()
            and _installed(connection, deployed)
            and fingerprint(connection) == self.verified
        )

    def recreate(self, connection: Connection, deployed: Sequence[Contract]) -> None:
        self._emptied = self.intact(connection, deployed)
        if not self._emptied:
            self.counts["full"] += 1
            _RECREATE(connection, deployed)
            return
        self.counts["fast"] += 1
        parameters = {"schemas": list(SCHEMAS), "system": MIGRATION_SCHEMA, "markers": MARKERS}
        tables = connection.scalars(_TABLES, parameters).all()
        # Like the drop, this refuses when a table outside the KN schemas refers to one of them.
        connection.exec_driver_sql(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY")

    def verify(self, connection: Connection, deployed: Sequence[Contract]) -> None:
        if self._emptied:
            return
        _VERIFY(connection, deployed)
        if self.verified is None and _untouched() and _registered(deployed):
            self.verified = fingerprint(connection)


def _registered(deployed: Sequence[Contract]) -> bool:
    return [item.digest for item in deployed] == [item.digest for item in module.deployment()]


# One per process: the fingerprint of the first full rebuild serves every later test.
REBUILD = FastRebuild()


def _lock_and_apply_platform(connection: Connection) -> None:
    """Lock the KN tables before their grants change, so that no ANALYZE holds a lock on one while
    it waits for this transaction. Plan task rebuild-autovacuum-deadlock does it in production."""
    parameters = {"schemas": list(SCHEMAS), "system": "", "markers": []}
    tables = connection.scalars(_TABLES, parameters).all()
    if tables:
        connection.exec_driver_sql(f"LOCK TABLE {', '.join(tables)} IN ACCESS EXCLUSIVE MODE")
    _PLATFORM(connection)


def install(monkeypatch: pytest.MonkeyPatch, rebuild: FastRebuild = REBUILD) -> None:
    monkeypatch.setattr(module, "apply_platform", _lock_and_apply_platform)
    monkeypatch.setattr(module, "_recreate_schemas", rebuild.recreate)
    monkeypatch.setattr(module, "_verify_schemas", rebuild.verify)


def install_for(monkeypatch: pytest.MonkeyPatch, node: pytest.Item) -> None:
    """Use the fast rebuild in this test unless it tests the rebuild itself."""
    if node.get_closest_marker(FULL_REBUILD_MARKER) is None:
        install(monkeypatch)
