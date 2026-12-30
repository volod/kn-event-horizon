"""An installed CSV adapter maps reviewed members to a registered relational projection."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any

from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError
from sqlalchemy.engine import Connection

from kn.archive.model import Metadata
from kn.contracts.model import Contract
from kn.contracts.sqlalchemy import metadata
from kn.engine.packages.adapter import PackageAdapter, PackageLoad
from kn.engine.packages.files import PackageError
from kn.engine.packages.layout import CsvDialect
from kn.engine.packages.storage import load_typed, record_snapshot, storage_contract
from kn.engine.packages.tabular import Package, csv_headers, parse_tables
from kn.engine.profile import deployed_contracts
from kn.sources.config.schema import CrawlerConfigError

type TypedLoader = Callable[[Connection, Package, Contract], None]


class CsvOptions(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_id: str
    version: str
    contract_digest: str
    access: str
    csv_dialect: CsvDialect
    tables: dict[str, str]


@dataclass(frozen=True, slots=True)
class CsvProjection:
    package: Package
    contract: Contract
    source_id: str
    access: str
    load_rows: TypedLoader

    @property
    def origin_uri(self) -> str:
        return f"urn:kn:package:{self.source_id}:{self.package.import_id}"

    @property
    def record_count(self) -> int:
        return sum(map(len, self.package.rows.values()))

    def load(self, connection: Connection, capture: Metadata) -> PackageLoad:
        inserted = record_snapshot(connection, capture, self.package, self.contract)
        if inserted:
            self.load_rows(connection, self.package, self.contract)
        restored = (self.contract, storage_contract()) if inserted else ()
        return PackageLoad({"import_id": self.package.import_id}, restored=restored)


def _load_rows(connection: Connection, package: Package, contract: Contract) -> None:
    load_typed(connection, metadata(contract), package)


def csv_adapter(
    contract_id: str,
    code_digest: Callable[[], str],
    *,
    fixed_source_id: str | None = None,
    load_rows: TypedLoader = _load_rows,
) -> PackageAdapter:
    def configure(config: dict[str, Any]) -> dict[str, JsonValue]:
        package = config["access"]["package"]
        declared = package["dataset_contract"]
        contract = _contract(contract_id, declared["version"])
        if (
            contract is None
            or declared["id"] != contract_id
            or config["parse"]["schema_fingerprint"] != contract.digest
        ):
            raise CrawlerConfigError(
                ("access", "package", "dataset_contract"),
                "datasetContract",
                "pin the registered dataset ID, version and contract digest",
            )
        if fixed_source_id is not None and config["identity"]["source_id"] != fixed_source_id:
            raise CrawlerConfigError(
                ("identity", "source_id"), "datasetSource", "use the dataset's stable source ID"
            )
        return _options(config, contract, fixed_source_id is None).model_dump(mode="json")

    def prepare(
        files: dict[str, bytes], source_id: str, options: dict[str, JsonValue]
    ) -> CsvProjection:
        try:
            profile = CsvOptions.model_validate(options)
        except ValidationError:
            raise PackageError("package_options") from None
        contract = _contract(contract_id, profile.version)
        if (
            contract is None
            or (profile.contract_id, profile.contract_digest) != (contract_id, contract.digest)
            or (fixed_source_id is not None and source_id != fixed_source_id)
        ):
            raise PackageError("dataset_contract")
        package = _parse_rows(files, contract, profile, source_id)
        return CsvProjection(package, contract, source_id, profile.access, load_rows)

    return PackageAdapter(configure, prepare, code_digest)


def _parse_rows(
    files: dict[str, bytes], contract: Contract, options: CsvOptions, source_id: str
) -> Package:
    try:
        return parse_tables(files, contract, options.tables, options.csv_dialect, source_id)
    except PackageError:
        raise
    except (KeyError, ValueError):
        raise PackageError("dataset_rows") from None


def _contract(contract_id: str, version: str) -> Contract | None:
    return next(
        (c for c in deployed_contracts() if (c.contract_id, c.version) == (contract_id, version)),
        None,
    )


def _options(config: dict[str, Any], contract: Contract, require_source_key: bool) -> CsvOptions:
    package = config["access"]["package"]
    expected = [item for item in package["expected_files"] if "headers" in item]
    csv_tables = {table.name: table for table in contract.tables if table.csv}
    members: dict[str, str] = {}
    for item in expected:
        path = item["path"]
        name = PurePosixPath(path).stem
        table = csv_tables.get(name)
        if (
            table is None
            or name in members
            or not item.get("required", True)
            or tuple(item["headers"]) != csv_headers(table)
            or "import_id" not in table.primary_key
            or (require_source_key and "dataset_source_id" not in table.primary_key)
        ):
            break
        members[name] = path
    else:
        if csv_tables and members.keys() == csv_tables.keys() and contract.source_profile:
            return CsvOptions(
                contract_id=contract.contract_id,
                version=contract.version,
                contract_digest=contract.digest,
                access=config["raw"]["redistribution"],
                csv_dialect=CsvDialect.model_validate(package["csv_dialect"]),
                tables=members,
            )
    raise CrawlerConfigError(
        ("access", "package", "expected_files"),
        "datasetFiles",
        "list each contracted CSV once with its ordered headers and snapshot key",
    )
