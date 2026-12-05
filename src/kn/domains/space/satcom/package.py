"""Read the historical SATCOM package shape through the shared CSV parser."""

from pathlib import Path

from kn.archive.model import MIB
from kn.contracts.model import Contract
from kn.engine.packages.files import PackageLimits, read_package_files
from kn.engine.packages.layout import CsvDialect
from kn.engine.packages.tabular import Package, parse_tables

__all__ = ["CSV_DIRECTORY", "SATCOM_LIMITS", "Package", "parse_package", "read_package"]

CSV_DIRECTORY = "reference_tables_enriched"
SATCOM_LIMITS = PackageLimits(
    max_archive_bytes=64 * MIB, max_unpacked_bytes=256 * MIB, max_files=512
)
DIALECT = CsvDialect(encoding="utf-8-sig", delimiter=",", quotechar='"')


def read_package(path: Path, contract: Contract) -> Package:
    return parse_package(read_package_files(path, SATCOM_LIMITS), contract)


def csv_members(contract: Contract) -> dict[str, str]:
    return {
        table.name: f"{CSV_DIRECTORY}/{table.name}.csv" for table in contract.tables if table.csv
    }


def parse_package(files: dict[str, bytes], contract: Contract) -> Package:
    members = csv_members(contract)
    expected = set(members.values())
    actual = {name for name in files if name.startswith(f"{CSV_DIRECTORY}/")}
    if actual != expected:
        raise ValueError(
            f"CSV files differ from contract: missing={sorted(expected - actual)}, "
            f"unexpected={sorted(actual - expected)}"
        )
    return parse_tables(files, contract, members, DIALECT)
