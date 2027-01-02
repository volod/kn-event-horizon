"""What the registered contracts say about the fields that a mapping names."""

from collections.abc import Iterable, Iterator

from kn.contracts.model import Contract, Field, Table
from kn.contracts.physical import extensions

# The source of the claim that a row cites. No contract extension names this column.
_SOURCE_COLUMN = "source_id"


def declared_fields(contracts: Iterable[Contract]) -> dict[str, Field]:
    return {field.field_id: field for table in _tables(contracts) for field in table.fields}


def own_fields(contracts: Iterable[Contract]) -> set[str]:
    """The fields of a row that KN fills from the claim: its times, its assertion and its evidence."""
    return {item for table in _tables(contracts) for item in _own(table)}


def observed_fields(contracts: Iterable[Contract]) -> set[str]:
    """The fields of the tables whose rows each cite the evidence of one record version."""
    observed = (table for table in _tables(contracts) if extensions(table).get("evidence"))
    return {field.field_id for table in observed for field in table.fields}


def _tables(contracts: Iterable[Contract]) -> Iterator[Table]:
    return (table for contract in contracts for table in contract.tables)


def _own(table: Table) -> Iterator[str]:
    traits = extensions(table)
    times, evidence = traits.get("temporalProfile") or {}, traits.get("evidence") or {}
    named = {times.get("recordedTime"), times.get("observedTime"), evidence.get("assertionField")}
    named.update(evidence.get("referenceFields", ()))
    if evidence:
        named.add(_SOURCE_COLUMN)
    return (field.field_id for field in table.fields if field.name in named)
