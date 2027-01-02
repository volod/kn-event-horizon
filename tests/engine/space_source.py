"""One synthetic curated source that states every registered space table, built from the specs."""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa

from kn.archive import Archive
from kn.cli import main
from kn.contracts.registry import registered_contracts
from kn.domains.space.contract import space_tables
from kn.domains.space.fixture_data import object_id, reference
from kn.domains.space.model import Field, Table
from kn.domains.space.schema import TABLES, field_id
from kn.identity.journal import Journal
from kn.identity.model import SourceKey
from kn.review.facts import refresh
from tests.engine.conftest import ProfileFile
from tests.engine.test_snapshot import invoke, rows
from tests.sources.lifecycle_support import SOURCE

type Record = dict[str, Any]

OBSERVATIONS = Path("domains/space/curation/observations.json")
OBJECTS = {object_id(table.name): table for table in TABLES if table.kind == "object"}
# What the writer takes from the claim of a reading, and what it derives.
META = {
    *("claim_id", "source_id", "source_version_id", "evidence_id", "assertion_type"),
    *("observed_at", "recorded_at", "projected_at", "fact_digest"),
}
DERIVED = {"ieee_band", "ieee_band_method"}
WKT = {
    "Point": "POINT(30.5234 50.4501)",
    "MultiPolygon": "MULTIPOLYGON(((30 50,31 50,31 51,30 50)))",
}
SPECIAL: dict[str, dict[str, Any]] = {
    "launch_payload": {"manifest_entry": None},
    "system_band_assignment": {
        "frequency_low_hz": 14_000_000_000,
        "frequency_high_hz": 14_500_000_000,
    },
    "tariff_observation": {"missing_reason": None, "currency": "USD"},
}
_KINDS = {"number": "number", "integer": "number", "boolean": "boolean", "timestamp": "timestamp"}
_SAMPLES = {"number": 2.5, "integer": 3, "boolean": True, "timestamp": "2026-01-15T14:00:00+02:00"}


def stated(table: Table) -> list[Field]:
    """The columns that a source states."""
    own = {item.name for item in table.fields if item.pk and table.kind == "observation"}
    left_out = META | DERIVED | own | {"kn_id"}
    return [item for item in table.fields if item.name not in left_out]


def native(table: str, column: str) -> str:
    return f"{table}.{column}"


def is_relation(column: str) -> bool:
    return column.endswith("_kn_id")


def mapping() -> dict[str, Any]:
    columns = [(table.name, item) for table in TABLES for item in stated(table)]
    fields = [_field(table, item) for table, item in columns if not is_relation(item.name)]
    relations = [
        {"native": native(table, item.name), "relation_id": field_id(table, item.name)}
        for table, item in columns
        if is_relation(item.name)
    ]
    return {
        "record_key": ["id"],
        "fields": fields,
        "relations": relations,
        "classes": [
            {"native": table.name, "class_id": table.entity_class} for table in OBJECTS.values()
        ],
        "identifiers": [
            {
                "native": "object",
                "namespace": "fixture-object",
                "issuing_authority": "fixture",
                "authority_level": "authoritative",
            }
        ],
    }


def _field(table: str, item: Field) -> dict[str, Any]:
    return {
        "native": native(table, item.name),
        "field_id": field_id(table, item.name),
        "type": "date" if item.partial_date else _KINDS.get(item.logical, "text"),
        **({"unit": item.unit[1]} if item.unit else {}),
        **({"cardinality": "many"} if item.policy == "accumulate" else {}),
    }


def every_table() -> list[Record]:
    """One record for each table, named after it. An observation record describes its subject."""
    return [record(table) for table in TABLES]


def only(*names: str) -> list[Record]:
    """The records of these tables and of every object that one of them names."""
    found: dict[str, Record] = {}
    left = list(names)
    while left:
        name = left.pop()
        if name in found:
            continue
        table = next(item for item in TABLES if item.name == name)
        found[name] = record(table)
        left.append(_owner(table))
        left.extend(
            OBJECTS[reference(item.name)].name for item in stated(table) if is_relation(item.name)
        )
    return [found[name] for name in sorted(found)]


def record(table: Table) -> Record:
    values = {native(table.name, item.name): _sample(table, item) for item in stated(table)}
    values.update({native(table.name, name): value for name, value in _special(table).items()})
    owner = _owner(table)
    return cited({"_class": owner, "id": table.name, "object": owner, **values})


def cited(values: Record) -> Record:
    return {
        "cited_uri": "https://operator-a.example/space",
        "captured_at": "2026-01-05T08:00:00Z",
        "curator": "fixture-analyst",
        **values,
    }


def _special(table: Table) -> dict[str, Any]:
    return SPECIAL.get(table.name, {})


def _owner(table: Table) -> str:
    """The object table whose object a record of this table describes."""
    if object_id(table.name) in OBJECTS:
        return OBJECTS[object_id(table.name)].name
    subject = next((item.name for item in table.fields if is_relation(item.name)), None)
    return "program" if subject is None else OBJECTS[reference(subject)].name


def _sample(table: Table, item: Field) -> Any:
    if is_relation(item.name):
        return OBJECTS[reference(item.name)].name
    if item.spatial:
        return WKT[item.spatial]
    if item.partial_date:
        return "2026-01"
    value = item.enum[0] if item.enum else _SAMPLES.get(item.logical, f"{table.name} {item.name}")
    return [value] if item.policy == "accumulate" else value


@dataclass
class SpaceSource:
    engine: sa.Engine
    root: Path
    profile: ProfileFile
    caplog: pytest.LogCaptureFixture
    runs: list[str] = field(default_factory=list)

    def load(self, records: list[Record]) -> dict[str, Any]:
        (self.root / OBSERVATIONS).write_text(json.dumps({"records": records}), encoding="ascii")
        with _as_loader(self.engine):
            result = invoke(self.profile, self.caplog)
        self.runs.append(result["run_id"])
        self.stays_projected()
        return result

    def tables(self) -> dict[str, list[dict[str, Any]]]:
        """The rows of every space table."""
        found = {}
        for name, table in space_tables().items():
            order = [column.name for column in table.primary_key]
            found[name] = rows(self.engine, table, *order)
        return found

    def stays_projected(self) -> None:
        """The stored rows are those that a projection of everything gives."""
        stored, again = self.tables(), self.projected_again()
        different = [name for name in stored if again[name] != stored[name]]
        assert not different, different

    def projected_again(self) -> dict[str, list[dict[str, Any]]]:
        """The rows that a projection of everything gives, without storing them."""
        with self.engine.connect() as connection:
            refresh(connection, Journal(self.root), registered_contracts())
            found = {}
            for name, table in space_tables().items():
                query = sa.select(table).order_by(*table.primary_key)
                found[name] = [dict(row) for row in connection.execute(query).mappings()]
            connection.rollback()
            return found

    def owner(self, key: str) -> str:
        """The KN ID that stands for the object of a record."""
        state = Journal(self.root).state()
        kn_id = state.link_owner(SourceKey(source=SOURCE, key=key))
        assert kn_id is not None
        (found,) = state.resolve(kn_id)
        return found

    def purge(self, run: int) -> None:
        """Withdraw every capture that expired once the one of this run did, counted from 1."""
        expiry = max(
            item.retention.expires_at
            for item in Archive.configured().iter_metadata()
            if item.batch.run_id == self.runs[run - 1] and item.retention.expires_at is not None
        )
        policy = self.root / "retention.json"
        policy.write_text("{}", encoding="ascii")
        assert main(["--json", "raw", "enforce-retention", "--at", expiry.isoformat()]) == 0
        self.stays_projected()

    def rebuilds_alike(self) -> None:
        live = self.tables()
        assert main(["--json", "db", "rebuild"]) == 0
        rebuilt = self.tables()
        different = [name for name in live if rebuilt[name] != live[name]]
        assert not different, different


@contextmanager
def _as_loader(engine: sa.Engine) -> Iterator[None]:
    """Transactions with the rights of an ordinary load. The test engine is an administrator."""

    def start(connection: sa.Connection) -> None:
        connection.exec_driver_sql("SET LOCAL ROLE kn_loader")

    sa.event.listen(engine, "begin", start)
    try:
        yield
    finally:
        sa.event.remove(engine, "begin", start)


def number(value: float | int) -> Decimal:
    return Decimal(str(value))
