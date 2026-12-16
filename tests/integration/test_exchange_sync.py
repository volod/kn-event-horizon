"""Development rebuild projects the exchange journal into the interchange schema."""

from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.db.rebuild import rebuild
from kn.interchange.ledger.contract import ledger_tables
from kn.interchange.ledger.model import Binding, FieldOwner
from kn.interchange.load import load
from kn.interchange.sync.model import Observation
from kn.interchange.sync.session import Session
from tests.interchange.ledger_fixture import BOUND, COUNTERPART, RECORDED, RESOURCE, claim, kn

pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[2]
FIELD = "part.mpn"


def _binding() -> Binding:
    return Binding(
        COUNTERPART,
        RESOURCE,
        "part:1001",
        kn("a1"),
        "1",
        BOUND,
        "active",
        "none",
        None,
        None,
        "permitted",
        claim("a1"),
    )


def test_rebuild_replays_the_exchange_journal(
    rebuild_connection: Connection, tmp_path: Path
) -> None:
    data = tmp_path / "exchange-data"
    session = Session(data, COUNTERPART, load(ROOT), claim("sync"))
    binding = _binding()
    session.bind(binding)
    session.own(FieldOwner(COUNTERPART, RESOURCE, FIELD, "kn", "permitted"))
    session.observe(
        Observation(
            binding, FIELD, "old", "new", "old", None, "third_party", "first_party", RECORDED
        )
    )
    rebuild(rebuild_connection, data_dir=data)
    tables = ledger_tables()
    stored = rebuild_connection.execute(sa.select(tables["bindings"])).mappings().one()
    sync = rebuild_connection.execute(sa.select(tables["field_sync"])).mappings().one()
    assert stored["kn_id"] == kn("a1")
    assert stored["counterpart_key"] == "part:1001"
    assert sync["sync_state"] == "kn_changed"
    assert sync["owner"] == "kn"
