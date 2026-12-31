"""Store typed dataset rows and source-scoped bookkeeping through the ODCS models."""

from collections.abc import Iterable, Iterator
from functools import cache
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.archive.model import Metadata
from kn.contracts.loader import load_contract
from kn.contracts.model import Contract, canonical
from kn.contracts.schemas import RESOURCES
from kn.contracts.sqlalchemy import metadata
from kn.engine.outcomes import RunFailure
from kn.engine.packages.files import file_manifest
from kn.engine.packages.tabular import Package

BATCH_SIZE = 500
IMPORTS = "dataset_imports"
FILES = "dataset_files"
ROWS = "dataset_rows"


@cache
def storage_contract() -> Contract:
    return load_contract(RESOURCES / "system" / "dataset-imports" / "1.0.0.json")


@cache
def _storage() -> sa.MetaData:
    return metadata(storage_contract())


def dataset_table(name: str) -> sa.Table:
    model = _storage()
    return model.tables[f"{model.schema}.{name}"]


def snapshot_record(connection: Connection, source_id: str, import_id: str) -> str | None:
    imports = dataset_table(IMPORTS)
    result: str | None = connection.scalar(
        sa.select(imports.c.archive_record_id).filter_by(source_id=source_id, import_id=import_id)
    )
    return result


def record_snapshot(
    connection: Connection, capture: Metadata, package: Package, contract: Contract
) -> bool:
    imports = dataset_table(IMPORTS)
    key = {"source_id": capture.batch.source_id, "import_id": package.import_id}
    contract_digest = connection.scalar(sa.select(imports.c.contract_digest).filter_by(**key))
    if contract_digest is not None:
        if contract_digest != contract.digest:
            raise RunFailure("schema_drift")
        return False
    connection.execute(
        imports.insert().values(
            **key,
            contract_id=contract.contract_id,
            contract_version=contract.version,
            contract_digest=contract.digest,
            adapter_version=contract.source_profile,
            archive_record_id=capture.record_id,
        )
    )
    insert_rows(
        connection, dataset_table(FILES), ({**key, **file} for file in file_manifest(package.files))
    )
    insert_rows(connection, dataset_table(ROWS), raw_cells(package, key))
    return True


def raw_cells(package: Package, key: dict[str, str]) -> Iterator[dict[str, Any]]:
    for name, rows in package.raw_rows.items():
        for line, raw in enumerate(rows, start=2):
            yield {**key, "table_name": name, "row_number": line, "cells_json": canonical(raw)}


def load_typed(connection: Connection, model: sa.MetaData, package: Package) -> None:
    prefix = f"{model.schema}." if model.schema else ""
    for name, rows in package.rows.items():
        insert_rows(connection, model.tables[f"{prefix}{name}"], rows)


def insert_rows(connection: Connection, table: sa.Table, rows: Iterable[dict[str, Any]]) -> None:
    batch = []
    for row in rows:
        batch.append(row)
        if len(batch) == BATCH_SIZE:
            connection.execute(table.insert(), batch)
            batch = []
    if batch:
        connection.execute(table.insert(), batch)
