"""Take what the loads of withdrawn packages wrote out, as a rebuild leaves it out.

A package has no claims. Its content is its typed rows, cells and file list, the review items that
its load opened and its report. Only the retention sweep calls this, as an administrator.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from itertools import batched
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.engine import Connection, RowMapping

from kn.archive import Archive
from kn.contracts.model import Contract
from kn.contracts.sqlalchemy import metadata
from kn.engine.packages.bundle import package_key
from kn.engine.packages.loaded import was_loaded
from kn.engine.packages.reports import remove_withdrawn_reports
from kn.engine.packages.storage import FILES, IMPORTS, ROWS, dataset_table, storage_contract
from kn.evidence.read import LOOKUP_BATCH, lookup
from kn.evidence.reviews import ReviewItem
from kn.evidence.store import evidence_tables
from kn.review.deleted_rows import forget, forget_evidence
from kn.review.model import Target

_IMPORT, _SOURCE = "import_id", "dataset_source_id"


@dataclass(frozen=True, slots=True)
class Withdrawn:
    datasets: int
    review_items: int


def withdraw_packages(
    connection: Connection, data_dir: Path, archive: Archive, contracts: Sequence[Contract]
) -> Withdrawn:
    """The captures that the rows still cite tell what is left, also after a sweep that stopped."""
    gone = {stone.record_id for stone in archive.tombstones()}
    found = Withdrawn(
        _withdraw_datasets(connection, archive, contracts, gone), _close_reviews(connection, gone)
    )
    remove_withdrawn_reports(data_dir, archive)
    return found


def _close_reviews(connection: Connection, gone: Collection[str]) -> int:
    """Delete the items that a withdrawn capture opened, with the decisions applied to them."""
    table = evidence_tables()[ReviewItem.TABLE]
    cited = sa.select(table.c.archive_record_id).distinct()
    held: set[str | None] = set(connection.scalars(cited))
    ended = sorted(capture for capture in held if capture is not None and capture in gone)
    rows = lookup(connection, table, table.c.archive_record_id, ended)
    items = {row[ReviewItem.KEY] for row in rows}
    for group in batched(ended, LOOKUP_BATCH):
        connection.execute(table.delete().where(table.c.archive_record_id.in_(group)))
    forget_evidence(connection, {ReviewItem.TABLE: items})
    return len(items)


def _withdraw_datasets(
    connection: Connection,
    archive: Archive,
    contracts: Sequence[Contract],
    gone: Collection[str],
) -> int:
    """Delete each dataset whose capture is gone, unless a kept one loaded the same package.

    A rebuild leaves out a capture whose load failed, so the rows cannot cite it.
    """
    imports = dataset_table(IMPORTS)
    ended = [
        row
        for row in connection.execute(sa.select(imports)).mappings().all()
        if row["archive_record_id"] in gone
    ]
    deleted: list[RowMapping] = []
    for row in ended:
        key = sa.and_(
            imports.c.source_id == row["source_id"], imports.c.import_id == row["import_id"]
        )
        named = archive.captures_named(row["source_id"], package_key(row["import_id"]))
        kept = [
            item.record_id
            for item in named
            if not archive.is_tombstoned(item)
            and was_loaded(archive.root, archive.metadata(item.record_id).batch)
        ]
        if kept:
            connection.execute(imports.update().where(key).values(archive_record_id=kept[0]))
        else:
            _delete(connection, contracts, row)
            deleted.append(row)
    if deleted:
        reviewed = _key_names((*contracts, storage_contract()))
        forget(connection, lambda target: any(_held(row, target, reviewed) for row in deleted))
    return len(ended)


def _key_names(contracts: Sequence[Contract]) -> dict[str, str]:
    return {
        field.field_id: field.name
        for contract in contracts
        for table in contract.tables
        for field in table.fields
        if field.primary_key
    }


def _held(row: RowMapping, target: Target, names: Mapping[str, str]) -> bool:
    """Whether the reviewed row belongs to the deleted dataset."""
    stored = target.contract_id == storage_contract().contract_id
    if not stored and target.contract_id != row["contract_id"]:
        return False
    key = {names.get(part.field_id): part.value for part in target.key}
    source = key.get("source_id" if stored else _SOURCE, row["source_id"])
    return bool(key.get(_IMPORT) == row["import_id"] and source == row["source_id"])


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
