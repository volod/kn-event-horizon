"""A full package and its delta give one result in either order, and repeats add nothing.

A delta that empties a field the importer has not seen yet is an omission, so a reordered import
lacks only that `source_empty` claim until the delta is imported again.
"""

from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts.model import canonical
from kn.evidence.read import claims
from kn.evidence.store import evidence_tables
from kn.interchange.import_read import open_package
from kn.interchange.importer import import_package
from kn.interchange.load import load
from kn.quality.project_root import discover_project_root
from tests.integration.stated_source import settle as _settle
from tests.integration.test_interchange_import import _ready, _signature
from tests.interchange.sealing import seal_package
from tests.interchange.supply_package import FETCHED as SUPPLY_AT
from tests.interchange.supply_package import LATER, PRODUCER, part_delta, supply_package

Outcome = tuple[tuple[str, ...], ...]


@pytest.mark.heavy
def test_a_delta_imported_before_its_full_package_gives_the_same_facts(
    rebuild_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    full, delta = _packages(tmp_path)
    in_order = _run(rebuild_connection, monkeypatch, tmp_path / "in-order", (full, delta))
    reordered = _run(rebuild_connection, monkeypatch, tmp_path / "reordered", (delta, full))
    repeated = _run(
        rebuild_connection, monkeypatch, tmp_path / "repeated", (delta, full, delta, full)
    )
    assert reordered[1] == in_order[1]
    assert set(reordered[0]) <= set(in_order[0])
    missing = set(in_order[0]) - set(reordered[0])
    assert {(row[1], row[-1]) for row in missing} <= {
        ("part.description_short", '{"kind":"missing","reason":"source_empty"}')
    }
    assert repeated == in_order


def _packages(tmp_path: Path) -> tuple[Path, Path]:
    contract = load(discover_project_root())
    built = supply_package(contract)
    full = seal_package(built.records, contract, producer=PRODUCER, as_of=SUPPLY_AT)
    opened = open_package(full, contract)
    delta = seal_package(
        (part_delta(opened.records, LATER),),
        contract,
        producer=PRODUCER,
        as_of=LATER,
        kind="delta",
        watermark=SUPPLY_AT,
    )
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "full.zip").write_bytes(full)
    (tmp_path / "delta.zip").write_bytes(delta)
    return tmp_path / "full.zip", tmp_path / "delta.zip"


def _run(
    connection: Connection,
    monkeypatch: pytest.MonkeyPatch,
    root: Path,
    order: tuple[Path, ...],
) -> tuple[tuple[tuple[str, ...], ...], Outcome]:
    root.mkdir()
    data = _ready(connection, monkeypatch, root)
    for path in order:
        import_package(path, data, connection=connection, producer=PRODUCER)
    outcome = _signature(connection), _facts(connection)
    _settle(connection)
    return outcome


def _facts(connection: Connection) -> Outcome:
    """Current facts by object and field, with the selected claim's value or the hold reason."""
    values = {
        claim.key: canonical(claim.value.model_dump(mode="json"))
        for claim in claims(connection, evidence_tables())
    }
    table = evidence_tables()["canonical_facts"]
    rows = connection.execute(
        sa.select(
            table.c.kn_id, table.c.field_id, table.c.claim_key, table.c.unresolved_reason
        ).where(table.c.knowledge_to.is_(None), table.c.valid_to.is_(None))
    )
    found = [
        (str(kn_id), str(field_id), values.get(str(key), "") if key else str(reason))
        for kn_id, field_id, key, reason in rows
    ]
    return tuple(sorted(found))
