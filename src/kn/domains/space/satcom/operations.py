"""Acquire and import SATCOM packages through the operator commands."""

from pathlib import Path

from kn.archive.config import archive_root
from kn.contracts import load_contract
from kn.contracts.model import Contract
from kn.contracts.registry import registered_contracts
from kn.contracts.schemas import SATCOM
from kn.db.connection import engine_from_env
from kn.db.governance import verify_contracts
from kn.domains.space.satcom.archive import archive
from kn.domains.space.satcom.importer import import_package
from kn.domains.space.satcom.package import SATCOM_LIMITS, Package, parse_package, read_package
from kn.engine.packages.locations import (
    DriveLocation,
    PackageLocation,
    configured_value,
    resolve_location,
)
from kn.engine.packages.staging import PackageStaging
from kn.quality.project_root import discover_project_root
from kn.review import store as review_store
from kn.review.journal import Journal as ReviewJournal
from kn.review.reports import write_report
from kn.review.targets import ContractResolver

_SOURCE = "KN_SATCOM_SOURCE"
_CREDENTIALS = "KN_GDRIVE_CREDENTIALS_FILE"
_DEFAULT_DIRECTORY = "satcom_enriched_package"


def satcom_operation(
    action: str, source: str | None, data_dir: Path | None, *, staged: bool = False
) -> dict[str, object]:
    try:
        root = discover_project_root()
    except FileNotFoundError:
        root = Path.cwd()
    data_dir = root / (data_dir or Path(configured_value("DATA_DIR", root) or ".data"))
    configured = configured_value(_SOURCE, root) if source is None else None
    location = resolve_location(source or configured, data_dir / _DEFAULT_DIRECTORY, root)
    if action == "fetch":
        return _fetch(root, location)
    contract = load_contract(SATCOM)
    if isinstance(location, DriveLocation) or staged or (action == "import" and configured):
        package = parse_package(_staging(root).latest_files(location), contract)
    else:
        package = read_package(location, contract)
    if action == "validate":
        return package.manifest()
    return _load(package, contract, data_dir)


def _staging(root: Path) -> PackageStaging:
    return PackageStaging(archive_root(root), "space", "satcom", SATCOM_LIMITS)


def _fetch(root: Path, location: PackageLocation) -> dict[str, object]:
    key = configured_value(_CREDENTIALS, root) if isinstance(location, DriveLocation) else None
    result = _staging(root).fetch(location, root / key if key else None)
    return {
        "status": result.status,
        "run_id": result.path.name,
        "import_id": result.manifest.snapshot,
        "staging": str(result.path),
    }


def _load(package: Package, contract: Contract, data_dir: Path) -> dict[str, object]:
    destination = archive(package, data_dir)
    contracts = registered_contracts()
    engine = engine_from_env()
    try:
        with engine.begin() as connection:
            review_store.lock(connection)
            verify_contracts(connection, contracts)
            changed = import_package(connection, package, contract)
            report = review_store.replay(
                connection,
                ReviewJournal(data_dir),
                ContractResolver.registered(contracts),
                contract_id=contract.contract_id,
            )
        result: dict[str, object] = {
            "import_id": package.import_id,
            "status": "imported" if changed else "already_imported",
            "archive": str(destination),
        }
        if report:
            result["verification_replay"] = str(write_report(data_dir, report))
        return result
    finally:
        engine.dispose()
