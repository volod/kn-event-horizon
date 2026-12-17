"""Round trip an interchange package through an empty rebuild."""

from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts.model import canonical
from kn.db.rebuild import rebuild
from kn.db.statements import SetConstraints
from kn.evidence.read import claims
from kn.evidence.store import evidence_tables
from kn.evidence.values import (
    BooleanValue,
    DateValue,
    Missing,
    NumberValue,
    ObjectValue,
    TextValue,
)
from kn.identity.journal import Journal
from kn.identity.model import SourceKey
from kn.interchange.evolution.chain import load_chain
from kn.interchange.import_model import PACKAGE_SOURCE_ID
from kn.interchange.import_read import open_package, seal_package
from kn.interchange.import_values import fetched_at
from kn.interchange.importer import import_package
from kn.interchange.load import load
from kn.interchange.model import CONTRACT_VERSION, FieldSpec, InterchangeContract
from kn.quality.project_root import discover_project_root
from kn.supply.contract import policies, supply_contract
from tests.interchange.builders import FETCHED, ORG, PART, attribute, stated
from tests.interchange.supply_package import FETCHED as SUPPLY_AT
from tests.interchange.supply_package import LATER, PRODUCER, part_delta, supply_package
from tests.supply.fixtures import PART as SUPPLY_PART

_CHAIN = Path(__file__).parents[1] / "fixtures" / "interchange" / "evolution" / "chain.json"
_OTHER = "kn:019b76da-a800-7000-8000-0000000000b1"
_LEI = "5493001KJTIIGC8Y1R12"
_LATER = "2026-02-15T12:00:00Z"


@pytest.mark.heavy
def test_supply_package_round_trip_is_idempotent_and_replays(
    rebuild_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    data = _ready(rebuild_connection, monkeypatch, tmp_path)
    contract = load(discover_project_root())
    built = supply_package(contract)
    payload = seal_package(
        built.records, contract, producer=PRODUCER, as_of=SUPPLY_AT, rights="permitted"
    )
    path = tmp_path / "supply.zip"
    path.write_bytes(payload)
    first = import_package(path, data, connection=rebuild_connection, producer=PRODUCER)
    assert first["status"] == "imported"
    assert first["same_producer"] is True
    assert int(str(first["claims"])) > 0
    opened = open_package(payload, contract, load_chain(_chain()))
    _compare(rebuild_connection, contract, opened.records, policies(supply_contract()))
    _same_ids(data, opened.records)
    journal = _journal(data)
    stored = _count(rebuild_connection)
    second = import_package(path, data, connection=rebuild_connection, producer=PRODUCER)
    assert second["claims"] == 0
    assert _count(rebuild_connection) == stored
    assert _journal(data) == journal
    delta = part_delta(opened.records, LATER)
    delta_path = tmp_path / "delta.zip"
    delta_path.write_bytes(
        seal_package(
            (delta,),
            contract,
            producer=PRODUCER,
            as_of=LATER,
            rights="permitted",
            kind="delta",
            watermark=SUPPLY_AT,
        )
    )
    changed = import_package(delta_path, data, connection=rebuild_connection, producer=PRODUCER)
    assert changed["claims"] == 1
    _delta_only(rebuild_connection)
    signature = _signature(rebuild_connection)
    _settle(rebuild_connection)
    rebuild(rebuild_connection, data_dir=data)
    assert _signature(rebuild_connection) == signature


def test_other_producer_stays_private_and_links_by_identifier(
    rebuild_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    data = _ready(rebuild_connection, monkeypatch, tmp_path)
    contract = load(discover_project_root())
    first_path = tmp_path / "other.zip"
    first_path.write_bytes(_sealed(contract, _organization(ORG, "Other Instruments")))
    imported = import_package(first_path, data, connection=rebuild_connection, producer=PRODUCER)
    assert imported["same_producer"] is False
    state = Journal(data).state()
    local = state.link_owner(_source("other-host", ORG))
    assert local is not None and local != ORG
    assert ORG not in state.objects
    found = _index(rebuild_connection)[(local, "organization.name")][0]
    assert found.evidence.rights == "owner_private"
    assert "CC0-1.0" in found.evidence.locator
    second_path = tmp_path / "other-again.zip"
    second_path.write_bytes(
        _sealed(contract, _organization(_OTHER, "Other Instruments Ltd", _LATER), as_of=_LATER)
    )
    import_package(second_path, data, connection=rebuild_connection, producer=PRODUCER)
    assert Journal(data).state().link_owner(_source("other-host", _OTHER)) == local


def test_older_package_imports_through_the_fixture_chain(
    rebuild_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    data = _ready(rebuild_connection, monkeypatch, tmp_path)
    contract = load(discover_project_root())
    record = _part(contract)
    record["contract_version"] = "0.0.1"
    record["fields"][0]["field_id"] = "part.mpn_code"
    path = tmp_path / "old.zip"
    path.write_bytes(_legacy(record))
    imported = import_package(
        path,
        data,
        connection=rebuild_connection,
        producer=PRODUCER,
        chain=load_chain(_CHAIN),
    )
    assert imported["same_producer"] is True
    found = _index(rebuild_connection)[(PART, "part.mpn")][0]
    assert isinstance(found.value, TextValue)
    assert found.value.text == "LM358DR"


def _ready(connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    data = tmp_path / "data"
    monkeypatch.setenv("DATA_DIR", str(data))
    monkeypatch.setenv("KN_RAW_ARCHIVE_DIR", str(tmp_path / "archive"))
    monkeypatch.setenv("KN_RAW_INDEX_DIR", str(tmp_path / "index"))
    monkeypatch.setenv("KN_INSTANCE_ID", PRODUCER)
    rebuild(connection, data_dir=data)
    return data


def _compare(
    connection: Connection,
    contract: InterchangeContract,
    records: tuple[dict[str, Any], ...],
    rules: dict[str, Any],
) -> None:
    indexed = _index(connection)
    outcomes = _outcomes(connection)
    for record in records:
        owner = _owner(record)
        for field in record["fields"]:
            if not isinstance(field, dict) or field.get("change") == "not_stated":
                continue
            spec = contract.fields_by_id[str(field["field_id"])]
            found = indexed[(owner, spec.field_id)]
            assert len(found) == 1
            _claim(found[0], field, spec)
            _selected_fact(outcomes, rules[spec.field_id], owner, spec.field_id, field)


def _claim(claim: Any, field: dict[str, Any], spec: FieldSpec) -> None:
    provenance = field["provenance"]
    evidence = claim.evidence
    assert evidence.origin_uri == provenance["origin_uri"]
    assert evidence.fetched_at == fetched_at(str(provenance["fetched_at"]))
    assert evidence.rights == provenance["licence"]
    assert evidence.locator == (
        f"claim:{provenance['claim_key']}/{provenance['record_version']}/{provenance['licence']}"
    )
    assert _stored(claim.value, field, spec)


def _stored(value: Any, field: dict[str, Any], spec: FieldSpec) -> bool:
    reason = field.get("missing_reason")
    if field.get("change") == "emptied" or reason == "source_empty":
        return isinstance(value, Missing) and value.reason == "source_empty"
    if isinstance(reason, str):
        return isinstance(value, Missing) and value.reason == reason
    return _typed(value, field["value"], spec)


def _selected_fact(
    outcomes: dict[tuple[str, str], str],
    rule: Any,
    owner: str,
    field_id: str,
    field: dict[str, Any],
) -> None:
    """A secondary package claim fills a fact only when the field policy admits it."""
    if field.get("missing_reason") == "source_empty":
        return
    outcome = outcomes.get((owner, field_id))
    if "value" not in field:
        assert outcome is None, field_id
        return
    if rule.minimum_evidence_class == "primary":
        assert outcome is None, field_id
        return
    # Accumulate keeps every eligible member; the high-impact hold applies to the other modes.
    if rule.high_impact and rule.mode != "accumulate":
        assert outcome == "review_pending", field_id
        return
    assert outcome == "selected", field_id


def _typed(value: Any, expected: object, spec: FieldSpec) -> bool:
    if spec.value_kind == "boolean":
        return isinstance(value, BooleanValue) and value.boolean is expected
    if spec.value_kind in {"integer", "decimal"}:
        return _number_value(value, expected, spec)
    if spec.value_kind == "date":
        return isinstance(value, DateValue) and value.date == expected
    if spec.value_kind == "kn_id":
        return isinstance(value, ObjectValue) and value.kn_id == expected
    if spec.value_kind == "json":
        return isinstance(value, TextValue) and value.text == canonical(expected)
    return isinstance(value, TextValue) and value.text == expected and value.language == "und"


def _number_value(value: Any, expected: object, spec: FieldSpec) -> bool:
    from decimal import Decimal

    if not isinstance(value, NumberValue):
        return False
    number = Decimal(expected) if isinstance(expected, str) else Decimal(int(expected))
    if value.number != number:
        return False
    if spec.unit is None:
        return value.normalized_unit is None
    return value.normalized_unit == spec.unit and value.conversion_rule == "stated"


def _delta_only(connection: Connection) -> None:
    indexed = _index(connection)
    description = indexed[(SUPPLY_PART, "part.description_short")]
    assert len(description) == 2
    latest = max(description, key=lambda item: item.evidence.fetched_at)
    assert isinstance(latest.value, Missing) and latest.value.reason == "source_empty"
    assert len(indexed[(SUPPLY_PART, "part.mpn")]) == 1


def _same_ids(data: Path, records: tuple[dict[str, Any], ...]) -> None:
    state = Journal(data).state()
    for record in records:
        if "lifecycle" not in record:
            continue
        item = state.objects[str(record["kn_id"])]
        assert item.entity_class == record["class"]
        assert item.state == "active"


def _organization(kn_id: str, name: str, at: str = FETCHED) -> dict[str, Any]:
    contract = load(discover_project_root())
    field = stated("organization.name", "added", value=name)
    field["provenance"]["fetched_at"] = at
    return {
        "class": "core.organization",
        "contract_version": CONTRACT_VERSION,
        "fields": [field],
        "identifiers": [{"authority": "authoritative", "namespace": "lei", "native_id": _LEI}],
        "identity_attributes": [
            attribute(contract, "core.organization", "organization.name", name)
        ],
        "kn_id": kn_id,
        "lifecycle": {"redirects": [], "state": "active"},
    }


def _part(contract: InterchangeContract) -> dict[str, Any]:
    return {
        "class": "core.manufacturer_part",
        "contract_version": CONTRACT_VERSION,
        "fields": [stated("part.mpn", "added", value="LM358DR")],
        "identifiers": [],
        "identity_attributes": [
            attribute(contract, "core.manufacturer_part", "part.manufacturer", ORG),
            attribute(contract, "core.manufacturer_part", "part.mpn", "LM358DR"),
        ],
        "kn_id": PART,
        "lifecycle": {"redirects": [], "state": "active"},
    }


def _sealed(
    contract: InterchangeContract, record: dict[str, Any], *, as_of: str = FETCHED
) -> bytes:
    return seal_package((record,), contract, producer="other-host", as_of=as_of, rights="permitted")


def _legacy(record: dict[str, Any]) -> bytes:
    from tests.interchange.test_package_import import _legacy as legacy

    return legacy(record, "0.0.1")


def _source(producer: str, kn_id: str) -> SourceKey:
    return SourceKey(source=PACKAGE_SOURCE_ID, key=f"{producer}:{kn_id}")


def _index(connection: Connection) -> dict[tuple[str, str], list[Any]]:
    grouped: dict[tuple[str, str], list[Any]] = {}
    for claim in claims(connection, evidence_tables()):
        if claim.source_id != PACKAGE_SOURCE_ID:
            continue
        grouped.setdefault((claim.kn_id, claim.field_id), []).append(claim)
    return grouped


def _outcomes(connection: Connection) -> dict[tuple[str, str], str]:
    table = evidence_tables()["canonical_facts"]
    rows = connection.execute(
        sa.select(
            table.c.kn_id, table.c.field_id, table.c.claim_key, table.c.unresolved_reason
        ).where(table.c.knowledge_to.is_(None))
    )
    result: dict[tuple[str, str], str] = {}
    for kn_id, field_id, key, reason in rows:
        result[(str(kn_id), str(field_id))] = "selected" if key is not None else str(reason)
    return result


def _count(connection: Connection) -> int:
    return sum(len(items) for items in _index(connection).values())


def _settle(connection: Connection) -> None:
    """Fire deferred evidence checks so a later rebuild can drop the tables."""
    names = tuple(
        sorted(
            str(key.name)
            for table in evidence_tables().values()
            for key in table.foreign_key_constraints
            if key.name
        )
    )
    connection.execute(SetConstraints("evidence", names, deferred=False))


def _signature(connection: Connection) -> tuple[tuple[str, ...], ...]:
    rows = []
    for items in _index(connection).values():
        for claim in items:
            rows.append(
                (
                    claim.kn_id,
                    claim.field_id,
                    claim.evidence.origin_uri,
                    claim.evidence.fetched_at.isoformat(),
                    claim.evidence.rights,
                    claim.evidence.locator,
                    canonical(claim.value.model_dump(mode="json")),
                )
            )
    return tuple(sorted(rows))


def _journal(data: Path) -> int:
    path = data / "identity" / "events-v1.jsonl"
    if not path.is_file():
        return 0
    return len([line for line in path.read_bytes().splitlines() if line])


def _chain() -> Path:
    return discover_project_root() / "contracts" / "interchange" / "upgrades" / "chain.json"


def _owner(record: dict[str, Any]) -> str:
    if "lifecycle" in record:
        return str(record["kn_id"])
    if isinstance(record.get("subject_kn_id"), str):
        return str(record["subject_kn_id"])
    return str(record["source_kn_id"])
