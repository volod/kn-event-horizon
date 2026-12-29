"""Development rebuild projects the exchange journal into the interchange schema."""

from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.db.rebuild import rebuild
from kn.interchange.ledger.contract import ledger_contract, ledger_tables
from kn.interchange.ledger.model import Binding, FieldOwner
from kn.interchange.ledger.series import observation_series
from kn.interchange.load import load
from kn.interchange.sync.model import Observation
from kn.interchange.sync.session import Session
from tests.integration.test_model_baseline import _drain_references
from tests.integration.undeclared_keys import undeclared_keys
from tests.interchange.ledger_fixture import (
    BOUND,
    CLASS_ID,
    COUNTERPART,
    RECORDED,
    RESOURCE,
    SECOND_RESOURCE,
    claim,
    kn,
)

pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[2]
FIELD = "part.mpn"


def _binding(resource: str) -> Binding:
    return Binding(
        COUNTERPART,
        resource,
        CLASS_ID,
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


def _stored(connection: Connection) -> dict[str, list[dict[str, object]]]:
    return {
        name: [
            dict(row)
            for row in connection.execute(
                sa.select(table).order_by(*table.primary_key.columns)
            ).mappings()
        ]
        for name, table in ledger_tables().items()
    }


def test_rebuild_replays_both_resources_of_one_object_once(
    rebuild_connection: Connection, tmp_path: Path
) -> None:
    data = tmp_path / "exchange-data"
    session = Session(data, COUNTERPART, load(ROOT), claim("sync"))
    for resource, owner in ((RESOURCE, "kn"), (SECOND_RESOURCE, "counterpart")):
        binding = _binding(resource)
        session.bind(binding)
        session.own(FieldOwner(COUNTERPART, resource, CLASS_ID, FIELD, owner, "permitted"))
        session.observe(
            Observation(
                binding, FIELD, "old", "new", "old", None, "third_party", "first_party", RECORDED
            )
        )
    rebuild(rebuild_connection, data_dir=data)
    first = _stored(rebuild_connection)
    resources = {row["binding_id"]: row["resource"] for row in first["bindings"]}
    assert sorted(resources.values()) == [RESOURCE, SECOND_RESOURCE]
    assert {row["kn_id"] for row in first["bindings"]} == {kn("a1")}
    assert {row["class_id"] for row in first["bindings"]} == {CLASS_ID}
    assert {row["ended_at"] for row in first["bindings"]} == {None}
    expected = {(RESOURCE, "kn"), (SECOND_RESOURCE, "counterpart")}
    assert {(row["resource"], row["owner"]) for row in first["field_owners"]} == expected
    assert {(resources[row["binding_id"]], row["owner"]) for row in first["field_sync"]} == expected
    assert {row["sync_state"] for row in first["field_sync"]} == {"kn_changed"}
    _drain_references(rebuild_connection, ledger_contract())
    rebuild_connection.exec_driver_sql("DROP SCHEMA interchange CASCADE")
    rebuild(rebuild_connection, data_dir=data)
    assert _stored(rebuild_connection) == first


def test_rebuild_projects_each_observation_once(
    rebuild_connection: Connection, tmp_path: Path
) -> None:
    data = tmp_path / "exchange-data"
    session = Session(data, COUNTERPART, load(ROOT), claim("sync"))
    offer, part = kn("a1"), kn("b1")
    price = {
        "price.currency": "USD",
        "price.customer_class": "account",
        "price.quantity": "1",
    }
    other = {**price, "price.quantity": "100"}
    bindings = (
        _observed("supplier_price_break", "core.price_observation", "91", offer, price),
        _observed("supplier_price_break", "core.price_observation", "92", offer, other),
        _observed("parameter", "core.parameter_observation", "41", part, {"parameter": "param.a"}),
        _observed("parameter", "core.parameter_observation", "42", part, {"parameter": "param.b"}),
        _template("7", "param.a"),
        _template("8", "param.b"),
    )
    for binding in bindings:
        session.bind(binding)
    rebuild(rebuild_connection, data_dir=data)
    first = _stored(rebuild_connection)
    assert len(first["bindings"]) == len(bindings)
    assert {row["kn_id"] for row in first["bindings"] if row["series"] == "param.a"} == {None}
    assert undeclared_keys(rebuild_connection, (ledger_contract(),)) == set()
    _drain_references(rebuild_connection, ledger_contract())
    rebuild_connection.exec_driver_sql("DROP SCHEMA interchange CASCADE")
    rebuild(rebuild_connection, data_dir=data)
    assert _stored(rebuild_connection) == first


def _observed(
    resource: str, class_id: str, key: str, subject: str, conditions: dict[str, str]
) -> Binding:
    return _row(resource, class_id, key, subject, observation_series(conditions))


def _template(key: str, field_id: str) -> Binding:
    return _row("parameter_template", "core.parameter_observation", key, None, field_id)


def _row(resource: str, class_id: str, key: str, subject: str | None, series: str) -> Binding:
    return Binding(
        COUNTERPART,
        resource,
        class_id,
        key,
        subject,
        "1",
        BOUND,
        "active",
        "none",
        None,
        None,
        "permitted",
        claim(key),
        series,
    )
