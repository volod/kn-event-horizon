"""Take the rows of withdrawn packages out of the database, as a rebuild leaves them out.

A package has no claims: its typed rows, cells and file list are its content. Only the retention
sweep calls this, as an administrator.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.engine import Connection, RowMapping

from kn.archive import Archive
from kn.contracts.model import Contract
from kn.contracts.sqlalchemy import metadata
from kn.engine.packages.bundle import package_key
from kn.engine.packages.storage import FILES, IMPORTS, ROWS, dataset_table

_IMPORT, _SOURCE = "import_id", "dataset_source_id"


def withdraw_datasets(
    connection: Connection, archive: Archive, contracts: Sequence[Contract]
) -> int:
    """Delete each dataset whose capture is gone, unless a kept capture holds the same package."""
    imports = dataset_table(IMPORTS)
    gone = {stone.record_id for stone in archive.tombstones()}
    ended = [
        row
        for row in connection.execute(sa.select(imports)).mappings().all()
        if row["archive_record_id"] in gone
    ]
    for row in ended:
        key = sa.and_(
            imports.c.source_id == row["source_id"], imports.c.import_id == row["import_id"]
        )
        named = archive.captures_named(row["source_id"], package_key(row["import_id"]))
        kept = [item.record_id for item in named if not archive.is_tombstoned(item)]
        if kept:
            connection.execute(imports.update().where(key).values(archive_record_id=kept[0]))
        else:
            _delete(connection, contracts, row)
    return len(ended)


def _delete(connection: Connection, contracts: Sequence[Contract], row: RowMapping) -> None:
    contract = next(
        item
        for item in contracts
        if (item.contract_id, item.version) == (row["contract_id"], row["contract_version"])
    )
    for table in reversed(metadata(contract).sorted_tables):
        if _IMPORT not in table.c:
            continue
        query = table.delete().where(table.c[_IMPORT] == row["import_id"])
        if _SOURCE in table.c:
            query = query.where(table.c[_SOURCE] == row["source_id"])
        connection.execute(query)
    for name in (ROWS, FILES, IMPORTS):
        table = dataset_table(name)
        connection.execute(
            table.delete().where(
                table.c.source_id == row["source_id"], table.c.import_id == row["import_id"]
            )
        )
