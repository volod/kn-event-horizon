"""Parse contract-shaped CSVs into typed rows and preserve their original cells."""

from dataclasses import dataclass

from kn.contracts.model import Contract, Field, Table
from kn.engine.packages.cells import Row, row
from kn.engine.packages.files import file_manifest, snapshot_identity
from kn.engine.packages.layout import CsvDialect, csv_rows


@dataclass(frozen=True)
class Package:
    import_id: str
    files: dict[str, bytes]
    rows: dict[str, list[Row]]
    raw_rows: dict[str, list[dict[str, str]]]

    def manifest(self) -> dict[str, object]:
        return {
            "import_id": self.import_id,
            "tables": {name: len(rows) for name, rows in self.rows.items()},
            "files": file_manifest(self.files),
        }


def csv_headers(table: Table) -> tuple[str, ...]:
    return tuple(
        field.name for field in table.fields if field.name not in {"import_id", "dataset_source_id"}
    )


def parse_tables(
    files: dict[str, bytes],
    contract: Contract,
    members: dict[str, str],
    dialect: CsvDialect,
    source_id: str = "",
) -> Package:
    snapshot = snapshot_identity(files)
    raw_rows: dict[str, list[dict[str, str]]] = {}
    rows: dict[str, list[Row]] = {}
    for table in contract.tables:
        if table.csv:
            member = members[table.name]
            headers = csv_headers(table)
            generated = {"import_id": snapshot}
            if any(field.name == "dataset_source_id" for field in table.fields):
                generated["dataset_source_id"] = source_id
            raw_rows[table.name] = []
            rows[table.name] = []
            for line, raw in csv_rows(files[member], dialect, member, headers):
                raw_rows[table.name].append(raw)
                rows[table.name].append(row(table, raw, generated, line))
    package = Package(snapshot, files, rows, raw_rows)
    _references(package, contract)
    return package


def _references(package: Package, contract: Contract) -> None:
    keys = {table.name: _table_keys(package, table) for table in contract.tables if table.csv}
    for table in contract.tables:
        if table.csv:
            for field in table.fields:
                _reference(package, table, field, keys)


def _table_keys(package: Package, table: Table) -> set[tuple[object, ...]]:
    values = [tuple(item[name] for name in table.primary_key) for item in package.rows[table.name]]
    if len(set(values)) != len(values):
        raise ValueError(f"{table.name}: duplicate primary key")
    return set(values)


def _reference(
    package: Package, table: Table, field: Field, keys: dict[str, set[tuple[object, ...]]]
) -> None:
    ref = field.reference
    if ref is None or ref.table not in keys:
        return
    for line, item in enumerate(package.rows[table.name], start=2):
        values = tuple(item[name] for name in ref.fields)
        if all(value is not None for value in values) and values not in keys[ref.table]:
            raise ValueError(
                f"{table.name}:{line}:{field.name}: unresolved {ref.table}.{ref.target_fields}"
            )
