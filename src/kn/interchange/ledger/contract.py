"""The registered exchange-ledger contract."""

from functools import cache

import sqlalchemy as sa

from kn.contracts.loader import load_contract
from kn.contracts.model import Contract
from kn.contracts.schemas import RESOURCES
from kn.contracts.sqlalchemy import metadata
from kn.interchange.ledger.document import CONTRACT_ID, SCHEMA

CONTRACT_PATH = RESOURCES / "interchange" / "1.0.0.json"
SOURCE_PATH = ("contracts", "core", "interchange", "ledger.odcs.json")

__all__ = [
    "CONTRACT_ID",
    "CONTRACT_PATH",
    "SCHEMA",
    "SOURCE_PATH",
    "ledger_contract",
    "ledger_tables",
]


@cache
def ledger_contract() -> Contract:
    """Load the registered ledger. The caller compiles or writes it."""
    return load_contract(CONTRACT_PATH)


@cache
def ledger_tables(schema: str | None = None) -> dict[str, sa.Table]:
    """Tables by name. Tests may compile them into a scratch schema."""
    return {table.name: table for table in metadata(ledger_contract(), schema).tables.values()}
