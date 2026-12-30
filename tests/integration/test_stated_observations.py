"""The export of the readings of an ordinary source that a later delivery empties."""

import json
from io import BytesIO
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.engine import Connection

from kn.archive import Archive
from kn.archive.model import BatchKey, Capture, Limits, Retention
from kn.contracts.model import canonical
from kn.engine.retention import enforce_retention
from kn.evidence.records import Time
from kn.evidence.values import TextValue
from kn.identity.model import SourceKey
from kn.identity.tracking.delivery import Delivery, SetItem, SetStatement, Statement
from kn.interchange.export.observations import WITHDRAWN_CONDITIONS
from kn.interchange.export.query import read_snapshot
from kn.interchange.field_values import fetched_at
from tests.archive.withdrawals import chosen
from tests.integration.stated_records import (
    observation,
    offer,
    organization,
    part,
    stated,
)
from tests.integration.stated_source import (
    CONTRACT,
    SOURCE,
    Record,
    StatedSource,
    evidence_rows,
    exported_records,
    object_record,
    ready_source,
)
from tests.interchange.builders import OFFER, PART
from tests.sample_keys import archive_id

FIRST, SECOND, THIRD = "2026-02-01T00:00:00Z", "2026-03-01T00:00:00Z", "2026-04-01T00:00:00Z"
A, B = {"warehouse": "a"}, {"warehouse": "b"}
VOLTAGE = {"parameter": "voltage"}
ONE, HUNDRED = {"break_qty": 1}, {"break_qty": 100}
FULL = {
    ("stock.quantity", canonical(A)): 40,
    ("stock.quantity", canonical(B)): 7,
    ("price.unit_price", canonical(ONE)): "0.42",
    ("price.unit_price", canonical(HUNDRED)): "0.31",
}
EMPTIED = FULL | {
    ("stock.quantity", canonical(A)): "source_empty",
    ("price.unit_price", canonical(ONE)): "source_empty",
}


@pytest.fixture
def source(
    seeded_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> StatedSource:
    return ready_source(seeded_connection, monkeypatch, tmp_path)


def reading(field_id: str, value: object, conditions: dict[str, Any], at: str) -> Record:
    """One observation of the offer that states one field. No value is an emptied field."""
    field = stated(field_id, value, conditions=conditions, at=at)
    if value is None:
        del field["value"]
        field |= {"change": "emptied", "missing_reason": "source_empty"}
    class_id = "core.stock_observation" if field_id[:5] == "stock" else "core.price_observation"
    return observation(class_id, OFFER, "core.supplier_offer", [field])


def objects() -> list[Record]:
    return [organization(CONTRACT), part(CONTRACT, PART, "LM358DR"), offer(CONTRACT)]


def full(at: str = FIRST) -> list[Record]:
    return [
        reading(field_id, value, json.loads(conditions), at)
        for (field_id, conditions), value in FULL.items()
    ]


def readings(connection: Connection) -> dict[tuple[str, str], object]:
    """What the next export states for each observed field and condition set."""
    return {
        (field["field_id"], canonical(field.get("conditions") or {})): field.get(
            "value", field.get("missing_reason")
        )
        for item in exported_records(connection)
        if "subject_kn_id" in item
        for field in item["fields"]
    }


def test_an_emptied_reading_is_exported_and_no_other_is_cleared(source: StatedSource) -> None:
    source.load(*objects(), *full())
    assert readings(source.connection) == FULL
    emptied = (
        reading("stock.quantity", None, A, SECOND),
        reading("price.unit_price", None, ONE, SECOND),
    )
    assert source.load(*emptied) == 2
    assert readings(source.connection) == EMPTIED
    source.rebuilds_give(evidence_rows(source.connection))
    assert readings(source.connection) == EMPTIED
    # A value that arrives later and is dated earlier does not return.
    source.load(*full("2026-01-20T00:00:00Z"))
    assert readings(source.connection) == EMPTIED


def _emptied_without_conditions() -> Record:
    """The emptied field names no conditions, and the field beside it tells the record apart."""
    second = reading("stock.quantity", None, A, SECOND)
    del second["fields"][0]["conditions"]
    second["fields"].append(stated("stock.kind", "on_hand", conditions=A, at=SECOND))
    return second


def test_an_emptied_claim_without_conditions_keeps_those_of_its_value(
    source: StatedSource,
) -> None:
    first = reading("stock.quantity", 40, A, FIRST)
    first["fields"].append(stated("stock.kind", "on_hand", conditions=A, at=FIRST))
    source.load(*objects(), first, reading("stock.quantity", 3, {}, FIRST))
    source.load(_emptied_without_conditions())
    expected = {
        ("stock.kind", canonical(A)): "on_hand",
        ("stock.quantity", canonical(A)): "source_empty",
        ("stock.quantity", "{}"): 3,
    }
    assert readings(source.connection) == expected
    source.rebuilds_give(evidence_rows(source.connection))
    assert readings(source.connection) == expected


def test_an_emptied_claim_whose_value_was_withdrawn_is_a_reported_loss(
    source: StatedSource,
) -> None:
    """Nothing tells which reading it empties, and the one without conditions has a value."""
    connection, archive = source.connection, Archive.configured()
    source.load(*objects(), reading("stock.quantity", 3, {}, FIRST))
    capture = _archived(archive)
    source.load(reading("stock.quantity", 40, A, FIRST), capture=capture)
    withdrawn = source.deliveries[-1]
    source.load(_emptied_without_conditions())
    with chosen(capture):
        enforce_retention(connection, archive, source.data, fetched_at(THIRD), None)
    # The source no longer has the value to deliver.
    source.deliveries.remove(withdrawn)
    source.rebuild()
    assert readings(connection) == {
        ("stock.kind", canonical(A)): "on_hand",
        ("stock.quantity", "{}"): 3,
    }
    omitted = read_snapshot(connection, "internal").omissions
    assert [(item.reason, item.field_id) for item in omitted] == [
        (WITHDRAWN_CONDITIONS, "stock.quantity")
    ]


def _archived(archive: Archive) -> str:
    """The archive record of one fetch of the source."""
    body = b"40"
    key = BatchKey(domain="microelectronics", source_id=SOURCE, run_id="value", batch_id="stated")
    capture = Capture(
        key="data",
        origin_uri="https://example.invalid/supply/1",
        fetched_at=fetched_at(FIRST),
        body=BytesIO(body),
        config_sha256="a" * 64,
        code_sha256="c" * 64,
        retention=Retention(access="internal", deletion_scope="fixture"),
    )
    archive.commit(key, (capture,), limits=Limits(len(body), len(body)))
    (stored,) = archive.iter_metadata()
    return stored.record_id


def test_a_set_that_lost_its_last_member_is_emptied_under_its_conditions(
    source: StatedSource,
) -> None:
    """The InvenTree import states a parameter as a set under the name of its template."""
    source.load(*objects())
    for at, values, expected in (
        (FIRST, ("3.3", "5"), None),
        (SECOND, ("3.3",), "3.3"),
        (THIRD, (), "source_empty"),
    ):
        members = tuple(
            SetItem(value=_text(value), conditions=VOLTAGE, locator="/data") for value in values
        )
        stated_set = SetStatement(field_id="parameter.raw_value", locator="/data", items=members)
        source.deliver(_parameter(at, sets=(stated_set,)))
        if expected is not None:
            key = ("parameter.raw_value", canonical(VOLTAGE))
            assert readings(source.connection) == {key: expected}


def test_an_emptied_claim_keeps_the_conditions_through_an_earlier_empty_one(
    source: StatedSource,
) -> None:
    source.load(*objects())
    for at, value, conditions in (
        (FIRST, _text("3.3"), VOLTAGE),
        (SECOND, None, {}),
        (THIRD, None, {}),
    ):
        name = Statement(
            field_id="parameter.native_name",
            value=value,
            conditions=conditions,
            # The event tells the two empty statements apart, so the second one is a claim too.
            event=Time(at=fetched_at(at), precision="day"),
            locator="/name",
        )
        assert source.deliver(_parameter(at, statements=(name,))) == 1
    key = ("parameter.native_name", canonical(VOLTAGE))
    assert readings(source.connection) == {key: "source_empty"}


def _text(value: str) -> TextValue:
    return TextValue(text=value, language="und")


def _parameter(at: str, **content: Any) -> Delivery:
    """One delivery of a parameter of the part."""
    return Delivery(
        record=SourceKey(source=SOURCE, key="fixture-parameter"),
        parent=object_record(PART),
        ordering="fetch",
        fetch_id=archive_id(f"fetch-{at}"),
        archive_record_id=archive_id(f"record-{at}"),
        fetched_at=fetched_at(at),
        origin_uri="https://example.invalid/parameter/1",
        locator_kind="json_pointer",
        rights="CC0-1.0",
        code_digest="0" * 64,
        contract_digest="0" * 64,
        assertion_type="declared",
        evidence_class="primary",
        **content,
    )
