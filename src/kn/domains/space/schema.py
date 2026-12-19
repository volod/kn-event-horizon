"""Canonical space table specifications used to emit the reviewed ODCS contract.

SATCOM snapshot tables keep their own names and `space.satcom.*` field IDs. Canonical tables use
the design's singular names and `space.<table>.*` field IDs, so the two contracts share the
`space` schema without sharing a table or a field ID.
"""

from kn.domains.space.model import Field, Table
from kn.domains.space.tables_objects import OBJECT_TABLES
from kn.domains.space.tables_obs import OBSERVATION_TABLES
from kn.domains.space.vocab import CONTRACT_ID, CONTRACT_VERSION, STORAGE_SCHEMA, STRUCTURAL_PREFIX

TABLES: tuple[Table, ...] = OBJECT_TABLES + OBSERVATION_TABLES

__all__ = [
    "CONTRACT_ID",
    "CONTRACT_VERSION",
    "STORAGE_SCHEMA",
    "TABLES",
    "Field",
    "Table",
    "field_id",
    "table_names",
]


def table_names() -> tuple[str, ...]:
    return tuple(table.name for table in TABLES)


def field_id(table: str, column: str) -> str:
    return f"{STRUCTURAL_PREFIX}{table}.{column}"
