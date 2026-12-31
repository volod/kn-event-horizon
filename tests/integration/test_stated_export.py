"""The export of each observation and relation that an ordinary source states."""

from pathlib import Path

import pytest
from sqlalchemy.engine import Connection

from kn.contracts.model import canonical
from kn.evidence.read import claims
from kn.evidence.store import evidence_tables
from kn.identity.journal import Journal
from kn.interchange.export.claim_read import _claims
from kn.interchange.export.observations import linked_fields
from kn.interchange.package_records import owner_id
from tests.integration.stated_records import (
    LATER,
    PRICE,
    records,
)
from tests.integration.stated_source import (
    CONTRACT,
    Record,
    StatedSource,
    evidence_rows,
    exported,
    exported_records,
    ready_source,
)
from tests.interchange.builders import OFFER
from tests.interchange.supply_package import PRODUCER
from tests.interchange.test_package_export import _field


@pytest.fixture
def source(
    seeded_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> StatedSource:
    return ready_source(seeded_connection, monkeypatch, tmp_path)


def test_an_export_states_each_observation_and_substitute(source: StatedSource) -> None:
    given = records(CONTRACT)
    source.load(*given)
    _in_journal_order(source)
    payload = exported(source.connection)
    assert exported(source.connection) == payload
    found = exported_records(source.connection)
    wanted = [item for item in given if "lifecycle" not in item]
    # Nothing else is stated, and no price is a field of its offer.
    assert len([item for item in found if "lifecycle" not in item]) == len(wanted)
    keys = _claim_keys(source.connection)
    for record in wanted:
        (same,) = (item for item in found if _identity(item) == _identity(record))
        _same_fields(same, record, keys)
    _supply_records(found)
    source.rebuilds_give(evidence_rows(source.connection))
    assert exported_records(source.connection) == found


def _supply_records(found: list[Record]) -> None:
    (offered,) = (item for item in found if item.get("kn_id") == OFFER)
    assert [field["field_id"] for field in offered["fields"]] == ["offer.sku", "offer.supplier"]
    prices = [item for item in found if item["class"] == "core.price_observation"]
    assert {_field(item, "price.unit_price")["value"] for item in prices} == {PRICE, LATER}
    assert len([item for item in found if item["class"] == "core.substitute_relation"]) == 3


def _claim_keys(connection: Connection) -> dict[str, tuple[str, str, str, str]]:
    """What each claim is about, by its key."""
    return {
        item.key: (
            item.kn_id,
            item.field_id,
            canonical(item.conditions),
            item.evidence.origin_uri,
        )
        for item in claims(connection, evidence_tables())
    }


def _same_fields(found: Record, record: Record, keys: dict[str, tuple[str, str, str, str]]) -> None:
    owner = owner_id(record)
    for field in record["fields"]:
        got = _field(found, field["field_id"])
        provenance, stated_at = got["provenance"], field["provenance"]
        assert (got["value"], got.get("conditions")) == (field["value"], field.get("conditions"))
        assert provenance["fetched_at"] == stated_at["fetched_at"]
        assert provenance["producer_instance_id"] == PRODUCER
        conditions = canonical(field.get("conditions") or {})
        named = owner, field["field_id"], conditions, stated_at["origin_uri"]
        assert keys[provenance["claim_key"]] == named
        assert provenance["origin_uri"] == stated_at["origin_uri"]


def _in_journal_order(source: StatedSource) -> None:
    """Of equal statements the export cites the one journaled first, so it reads them that way."""
    state = Journal(source.data).state()
    owned = frozenset(linked_fields(CONTRACT))
    found = _claims(source.connection, owned, frozenset(state.objects))
    places = [state.positions[str(item.source_version_id)] for item in found]
    assert len(places) > 1
    assert places == sorted(places)
    assert [item.key for item in found] != sorted(item.key for item in found)


def _identity(record: Record) -> tuple[object, ...]:
    conditions = canonical(sorted({canonical(f.get("conditions")) for f in record["fields"]}))
    owner = record.get("subject_kn_id") or record.get("source_kn_id")
    return record["class"], owner, record.get("target_kn_id"), conditions
