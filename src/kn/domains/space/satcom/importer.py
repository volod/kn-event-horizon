"""Transactional, snapshot-scoped projections with original CSV cells alongside typed values."""

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts.model import Contract
from kn.contracts.sqlalchemy import metadata
from kn.domains.space.satcom.package import Package
from kn.engine.packages.files import file_manifest
from kn.engine.packages.storage import insert_rows, load_typed, raw_cells

IMPORT_LOCK_NAMESPACE = 0x4B4E494D


def import_package(
    connection: Connection, package: Package, contract: Contract, schema: str | None = None
) -> bool:
    """Return false for an existing identical snapshot. The caller commits or rolls back."""
    model = metadata(contract, schema)
    prefix = f"{model.schema}." if model.schema else ""
    imports = model.tables[f"{prefix}satcom_imports"]
    if connection.dialect.name == "postgresql":
        token = int(package.import_id[:8], 16) & 0x7FFFFFFF
        connection.execute(sa.select(sa.func.pg_advisory_xact_lock(IMPORT_LOCK_NAMESPACE, token)))
    existing = (
        connection.execute(sa.select(imports).where(imports.c.import_id == package.import_id))
        .mappings()
        .one_or_none()
    )
    if existing:
        if existing["contract_digest"] != contract.digest:
            raise ValueError(
                "snapshot already exists under a different contract; use a reviewed replay"
            )
        return False
    connection.execute(
        imports.insert(),
        {
            "import_id": package.import_id,
            "contract_version": contract.version,
            "contract_digest": contract.digest,
            "adapter_version": contract.source_profile,
        },
    )
    insert_rows(
        connection,
        model.tables[f"{prefix}satcom_files"],
        ({"import_id": package.import_id, **file} for file in file_manifest(package.files)),
    )
    load_typed(connection, model, package)
    insert_rows(
        connection,
        model.tables[f"{prefix}satcom_rows"],
        raw_cells(package, {"import_id": package.import_id}),
    )
    return True
