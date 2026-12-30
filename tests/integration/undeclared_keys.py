"""Find a key or a digest in a stored text column that declares no role.

Lint reads the name and the description of a column. This check reads what the writers store.
"""

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts.model import Contract
from kn.contracts.physical import extensions

_SHAPES = r"^((sha256:)?[0-9a-f]{64}|kn:[0-9a-f-]{36}|urn:uuid:[0-9a-f-]{36}|[a-z][a-z0-9]*-[0-9a-f]{32})$"
_DECLARED = ("key", "nestedKeys", "enum", "enumRef", "partialDate", "spatialProfile")
# Values of any attribute, whose role the attribute definition states.
_ANY_VALUE = {"identity.attributes.original", "identity.attributes.normalized"}
# Several objects in one text column: the planned task `space-row-writer` gives them rows.
_PLANNED = {"space.service.enabling_constellations"}


def undeclared_keys(connection: Connection, contracts: tuple[Contract, ...]) -> set[str]:
    found: set[str] = set()
    for contract in contracts:
        for table in contract.tables:
            for field in table.fields:
                if field.logical_type != "string" or set(_DECLARED) & extensions(field).keys():
                    continue
                column: sa.ColumnClause[str] = sa.column(field.name, sa.Text())
                stored = sa.table(table.name, column, schema=contract.schema)
                query = sa.select(sa.exists().select_from(stored).where(column.op("~")(_SHAPES)))
                if connection.scalar(query):
                    found.add(f"{contract.schema}.{table.name}.{field.name}")
    return found - _ANY_VALUE - _PLANNED
