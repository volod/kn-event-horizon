"""Group acceptance: recover two producers' history with no surviving SQL projection."""

import io
import zipfile
from pathlib import Path

import pytest
import sqlalchemy as sa

from kn.contracts.registry import registered_contracts
from kn.db.rebuild import rebuild
from kn.evidence.ranking import Audience
from kn.identity import store
from kn.identity.journal import Journal
from kn.identity.model import Merge
from kn.interchange.export.package import build_package
from kn.interchange.export.query import read_snapshot
from kn.interchange.importer import import_bytes
from kn.interchange.load import load
from kn.quality.project_root import discover_project_root
from kn.review.facts import refresh
from tests.integration.test_identity_lifecycle import _decision_ids, _submit
from tests.integration.test_interchange_import import (
    _OTHER,
    _organization,
    _package_paths,
    _sealed,
    _source,
)
from tests.integration.test_interchange_observation_export import (
    _offer,
    _part,
    _price,
    _seal,
)
from tests.integration.test_interchange_observation_export import (
    _organization as maker,
)
from tests.integration.test_model_baseline import _snapshot
from tests.integration.test_package_corrections import DATES, NAMES, _rows
from tests.interchange.builders import OFFER, ORG, OTHER_PART, PART, emptied, stated
from tests.interchange.inventree.import_support import claims, facts
from tests.interchange.supply_package import PRODUCER

PRIVATE_PRICE = "91.73"
WEBSITE = "https://withdrawn.invalid"


def _catalogue() -> bytes:
    contract = load(discover_project_root())
    price = _price(100, PRIVATE_PRICE)
    for field in price["fields"]:
        field["provenance"]["licence"] = "owner_private"
    duplicate = _part(contract, OTHER_PART, "LM358-ALIAS")
    return _seal(
        contract,
        (maker(contract), _part(contract, PART, "LM358DR"), duplicate, _offer(contract), price),
    )


def _recover(engine: sa.Engine, data: Path) -> None:
    with engine.begin() as connection:
        rebuild(connection, data_dir=data)


def _supplier(engine: sa.Engine, data: Path) -> str:
    contract = load(discover_project_root())
    # A correction to the same capture arrives with an older package timestamp.
    for index, date in enumerate((DATES[2], DATES[0], DATES[1])):
        record = _organization(_OTHER, NAMES[min(index, 1)])
        if index == 0:
            record["fields"].append(stated("organization.website", "added", value=WEBSITE))
        elif index == 2:
            record["fields"] = [emptied("organization.website")]
            record["fields"][0]["provenance"]["fetched_at"] = date
        with engine.begin() as connection:
            import_bytes(_sealed(contract, record, as_of=date), data, connection=connection)
    owner = Journal(data).state().link_owner(_source("other-host", _OTHER))
    assert owner and owner != _OTHER
    return owner


def _expected(engine: sa.Engine, data: Path, owner: str) -> None:
    state = Journal(data).state()
    assert state.link_owner(_source("other-host", _OTHER)) == owner
    assert state.resolve(OTHER_PART) == (PART,)
    rows = claims(engine)
    by_key = {row["claim_key"]: row for row in rows}
    assert (OTHER_PART, "LM358-ALIAS") in {(row["kn_id"], row["value_text"]) for row in rows}
    assert "FORBIDDEN" not in {row["value_text"] for row in rows}
    assert len(by_key) == len(rows) == 13
    _supplier_history(engine, owner, by_key)
    (price,) = [row for row in rows if row["field_id"] == "price.unit_price"]
    assert price["kn_id"] == OFFER and str(price["value_number"].normalize()) == PRIVATE_PRICE
    assert price["rights"] == "owner_private" and price["locator"].startswith("claim:")
    assert any(row["kn_id"] == ORG and row["value_text"] == "Example Instruments" for row in rows)
    with engine.connect() as connection:
        assert len(_decision_ids(connection)) == 1
        _public(connection)


def _supplier_history(engine: sa.Engine, owner: str, by_key: dict) -> None:
    rows = by_key.values()
    assert {row["rights"] for row in rows if row["kn_id"] == owner} == {"owner_private"}
    names = [row for row in rows if (row["kn_id"], row["field_id"]) == (owner, "organization.name")]
    assert {row["value_text"] for row in names} == set(NAMES[:2])
    (current,) = [
        fact for fact in facts(engine, owner, "organization.name") if fact["knowledge_to"] is None
    ]
    assert by_key[current["claim_key"]]["value_text"] == NAMES[1]
    assert {row["change_kind"] for row in rows if row["field_id"] == "organization.website"} == {
        "added",
        "emptied",
    }


def _public(connection: sa.Connection) -> None:
    payload = build_package(
        read_snapshot(connection, "internal"),
        load(discover_project_root()),
        Audience(rights=frozenset({"CC0-1.0"})),
        producer_instance_id=PRODUCER,
        watermark=None,
    )
    with zipfile.ZipFile(io.BytesIO(payload)) as package:
        content = b"\n".join(package.read(name) for name in package.namelist())
    assert b"LM358DR" in content
    assert PRIVATE_PRICE.encode() not in content and WEBSITE.encode() not in content


def _projection(engine: sa.Engine) -> tuple:
    with engine.connect() as connection:
        return (
            _rows(connection),
            _snapshot(connection, [store.contract()]),
            _decision_ids(connection),
        )


def _durable(root: Path) -> dict[Path, bytes]:
    return {
        p.relative_to(root): p.read_bytes()
        for p in root.rglob("*")
        if p.is_file() and (p.suffix == ".jsonl" or "archive" in p.parts)
    }


@pytest.mark.heavy
@pytest.mark.full_rebuild
def test_durable_history(
    committed_engine: sa.Engine, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    data = _package_paths(monkeypatch, tmp_path)
    monkeypatch.setenv("KN_ENVIRONMENT", "development")
    engine = committed_engine
    _recover(engine, data)
    payload = _catalogue()
    with pytest.raises(RuntimeError, match="before commit"), engine.begin() as connection:
        assert import_bytes(payload, data, connection=connection)["claims"] == 9
        raise RuntimeError("before commit")
    assert Journal(data).read() and not claims(engine)
    _recover(engine, data)
    prior = _projection(engine)
    with engine.begin() as connection:
        assert import_bytes(payload, data, connection=connection)["claims"] == 0
    assert _projection(engine) == prior
    owner = _supplier(engine, data)
    with engine.begin() as connection:
        _submit(connection, Journal(data), Merge(kn_id=OTHER_PART, survivor=PART), "duplicate")
        # Recompute facts for the survivor before comparing them with a clean projection.
        refresh(connection, Journal(data), registered_contracts(), replace_history=True)
    # A live delivery to the merged ID must not create a fresh version.
    late = _part(load(discover_project_root()), OTHER_PART, "FORBIDDEN")
    with engine.begin() as connection:
        assert (
            import_bytes(
                _seal(load(discover_project_root()), (late,)), data, connection=connection
            )["claims"]
            == 0
        )
    _expected(engine, data, owner)
    before, durable = _projection(engine), _durable(tmp_path)
    for _ in range(2):
        _recover(engine, data)
        _expected(engine, data, owner)
        assert _projection(engine) == before
        assert _durable(tmp_path) == durable
