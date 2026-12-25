"""Packages that state two values of one source capture load in any order, and a rebuild agrees."""

from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.db.rebuild import rebuild
from kn.engine import loader
from kn.evidence.read import claims
from kn.evidence.store import evidence_tables
from kn.evidence.values import TextValue
from kn.identity.journal import Journal
from kn.identity.tracking.claims import MissingPredecessor
from kn.identity.tracking.writer import SqlClaims
from kn.interchange import importer
from kn.interchange.import_read import seal_package
from kn.interchange.importer import import_package
from kn.interchange.load import load
from kn.quality.project_root import discover_project_root
from tests.integration.test_interchange_import import (
    _LEI,
    _OTHER,
    _organization,
    _ready,
    _sealed,
    _settle,
)
from tests.interchange.builders import FETCHED, ORG, emptied, stated
from tests.interchange.supply_package import PRODUCER

DATES = ("2026-03-01T00:00:00Z", "2026-03-02T00:00:00Z", "2026-03-03T00:00:00Z")
NAMES = ("Alpha Instruments", "Beta Instruments", "Gamma Instruments")
LEIS = {ORG: _LEI, _OTHER: "529900T8BM49AURSDO55"}

type Rows = dict[str, list[dict[str, object]]]


@pytest.mark.parametrize("dates", [(0, 1, 2), (2, 1, 0), (1, 2, 0)])
@pytest.mark.parametrize("names", [(0, 1, 2), (2, 1, 0)])
def test_the_last_imported_value_of_one_capture_is_current(
    rebuild_connection: Connection,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    dates: tuple[int, ...],
    names: tuple[int, ...],
) -> None:
    connection = rebuild_connection
    data = _ready(connection, monkeypatch, tmp_path)
    contract = load(discover_project_root())
    for number, (date, name) in enumerate(zip(dates, names, strict=True)):
        path = tmp_path / f"{number}.zip"
        record = _organization(ORG, NAMES[name])
        path.write_bytes(_sealed(contract, record, as_of=DATES[date]))
        import_package(path, data, connection=connection, producer=PRODUCER)
        assert _current_name(connection) == NAMES[name]
    stored = _rows(connection)
    assert len(stored["claims"]) == len(NAMES)
    assert len(stored["canonical_facts"]) == 1
    order: list[str] = []
    replay = importer.replay_interchange
    monkeypatch.setattr(
        importer,
        "replay_interchange",
        lambda *given: order.append(given[3].fetched_at.date().isoformat()) or replay(*given),
    )
    _rebuilds_give(connection, data, stored)
    assert order == [DATES[date][:10] for date in dates]


def test_a_value_stated_again_is_a_sighting_and_not_a_correction(
    rebuild_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    connection = rebuild_connection
    data = _ready(connection, monkeypatch, tmp_path)
    contract = load(discover_project_root())
    for number, name in enumerate((NAMES[0], NAMES[1], NAMES[0])):
        path = tmp_path / f"{number}.zip"
        path.write_bytes(_sealed(contract, _organization(ORG, name), as_of=DATES[number]))
        import_package(path, data, connection=connection, producer=PRODUCER)
    assert _current_name(connection) == NAMES[1]
    _rebuilds_give(connection, data, _rows(connection), times=2)


def test_a_rebuild_restores_an_import_repeated_after_another_package(
    rebuild_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    connection = rebuild_connection
    data = _ready(connection, monkeypatch, tmp_path)
    both = _package(tmp_path, 0, ORG, _OTHER)
    track, tracked = loader.track, []

    def interrupted(*given: Any, **named: Any) -> Any:
        if tracked:
            raise RuntimeError("interrupted")
        tracked.append(given[2].statements[0].value.text)
        return track(*given, **named)

    with monkeypatch.context() as patched:
        patched.setattr(loader, "track", interrupted)
        with pytest.raises(RuntimeError, match="interrupted"), connection.begin_nested():
            import_package(both, data, connection=connection, producer=PRODUCER)
    # The other package states only the organization that the interrupted import did not reach.
    (missed,) = (kn_id for kn_id in (ORG, _OTHER) if not tracked[0].endswith(kn_id[-2:]))
    for path in (_package(tmp_path, 1, missed), both):
        import_package(path, data, connection=connection, producer=PRODUCER)
    stored = _rows(connection)
    assert sorted(str(row["change_kind"]) for row in stored["claims"]) == [
        "added",
        "added",
        "changed",
    ]
    _rebuilds_give(connection, data, stored)


@pytest.mark.parametrize("dates", [(0, 1), (1, 0)])
@pytest.mark.parametrize("fetched", [FETCHED, "2026-01-14T12:00:00Z", "2026-01-16T12:00:00Z"])
@pytest.mark.parametrize("repeated", [False, True])
def test_a_rebuild_leaves_out_a_field_that_was_empty_on_first_sight(
    rebuild_connection: Connection,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    dates: tuple[int, int],
    fetched: str,
    repeated: bool,
) -> None:
    connection = rebuild_connection
    data = _ready(connection, monkeypatch, tmp_path)
    contract = load(discover_project_root())
    empty = _organization(ORG, NAMES[1])
    empty["fields"] = [emptied("organization.name")]
    empty["fields"][0]["provenance"]["fetched_at"] = fetched
    paths = []
    for record, date in zip((empty, _organization(ORG, NAMES[1])), dates, strict=True):
        paths.append(tmp_path / f"{len(paths)}.zip")
        paths[-1].write_bytes(_sealed(contract, record, as_of=DATES[date]))
    # A second import of the first package finds the field stated, and then empties it.
    for path in (*paths, *paths[:repeated]):
        import_package(path, data, connection=connection, producer=PRODUCER)
    stored = _rows(connection)
    kinds = [row["change_kind"] for row in stored["claims"]]
    assert kinds.count("added") == 1
    assert kinds.count("emptied") == (repeated and fetched >= FETCHED)
    _rebuilds_give(connection, data, stored)


def test_a_rebuild_completes_an_import_that_the_journal_does_not_name(
    rebuild_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    connection = rebuild_connection
    data = _ready(connection, monkeypatch, tmp_path)
    contract = load(discover_project_root())
    both = [_organization(ORG, name) for name in NAMES[:2]]
    both[0]["fields"].append(stated("organization.website", "added", value="https://a.invalid"))
    both[1]["fields"].append(emptied("organization.website"))
    paths = [tmp_path / f"{number}.zip" for number in range(2)]
    for path, record, date in zip(paths, both, DATES, strict=False):
        path.write_bytes(_sealed(contract, record, as_of=date))
    import_package(paths[0], data, connection=connection, producer=PRODUCER)
    with monkeypatch.context() as patched:
        patched.setattr(loader, "track", _interrupted)
        with pytest.raises(RuntimeError, match="interrupted"), connection.begin_nested():
            import_package(paths[1], data, connection=connection, producer=PRODUCER)
    _settle(connection)
    rebuild(connection, data_dir=data)
    stored = _rows(connection)
    assert sorted(str(row["change_kind"]) for row in stored["claims"]) == [
        "added",
        "added",
        "changed",
        "emptied",
    ]
    _rebuilds_give(connection, data, stored)


def _interrupted(*_: Any, **__: Any) -> Any:
    raise RuntimeError("interrupted")


def test_an_import_without_the_previous_claim_is_refused(
    rebuild_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    connection = rebuild_connection
    data = _ready(connection, monkeypatch, tmp_path)
    paths = [_package(tmp_path, number, ORG) for number in range(2)]
    import_package(paths[0], data, connection=connection, producer=PRODUCER)
    stored = _rows(connection)
    monkeypatch.setattr(SqlClaims, "stored_claims", lambda *_: ())
    with pytest.raises(MissingPredecessor), connection.begin_nested():
        import_package(paths[1], data, connection=connection, producer=PRODUCER)
    assert _rows(connection) == stored


def _package(folder: Path, number: int, *kn_ids: str) -> Path:
    """Package `number` names organizations; every package describes one source capture."""
    path = folder / f"names-{number}.zip"
    records = []
    for kn_id in kn_ids:
        record = _organization(kn_id, f"{NAMES[number]} {kn_id[-2:]}")
        record["identifiers"][0]["native_id"] = LEIS[kn_id]
        records.append(record)
    contract = load(discover_project_root())
    path.write_bytes(
        seal_package(
            tuple(records),
            contract,
            producer="other-host",
            as_of=DATES[number],
            rights="permitted",
        )
    )
    return path


def _rebuilds_give(connection: Connection, data: Path, stored: Rows, times: int = 1) -> None:
    journal = len(Journal(data).read())
    for _ in range(times):
        _settle(connection)
        rebuild(connection, data_dir=data)
        assert _rows(connection) == stored
        assert len(Journal(data).read()) == journal


def _current_name(connection: Connection) -> str | None:
    facts = evidence_tables()["canonical_facts"]
    key = connection.scalar(
        sa.select(facts.c.claim_key).where(
            facts.c.field_id == "organization.name", facts.c.knowledge_to.is_(None)
        )
    )
    values = {
        item.key: item.value.text
        for item in claims(connection, evidence_tables())
        if isinstance(item.value, TextValue)
    }
    return values.get(str(key))


def _rows(connection: Connection) -> Rows:
    result: Rows = {}
    for name in ("claims", "canonical_facts", "selection_outcomes", "review_items"):
        table = evidence_tables()[name]
        query = sa.select(table).order_by(*table.primary_key.columns)
        result[name] = [dict(row) for row in connection.execute(query).mappings()]
    return result
