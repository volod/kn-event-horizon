"""Every member of a set field that sources state reaches a package or a plan, or is reported."""

from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy.engine import Connection

from kn.evidence.ranking import Audience
from kn.evidence.records import Time
from kn.evidence.values import TextValue
from kn.identity.tracking.delivery import SetItem, SetStatement
from kn.interchange.export.query import read_snapshot
from kn.interchange.export.render import RIGHTS_REASON
from kn.interchange.export.ties import SET_MEMBERS
from kn.interchange.package_files import read_frame
from tests.integration.stated_records import organization, stated
from tests.integration.stated_source import (
    CONTRACT,
    StatedSource,
    delivery,
    evidence_rows,
    exported,
    ready_source,
)
from tests.interchange.builders import ORG
from tests.interchange.inventree.test_write_export import _plan
from tests.interchange.sealing import read_records
from tests.organization_roles import DISTRIBUTOR, MANUFACTURER, ROLE
from tests.sample_keys import archive_id

ALIAS = "organization.alias"
PUBLIC, PRIVATE = "CC0-1.0", "owner_private"
SHARED = Audience(rights=frozenset({PUBLIC}))
STARTS = Time(at=datetime(2025, 1, 1, tzinfo=UTC), precision="day")
BOTH = [MANUFACTURER, DISTRIBUTOR]


@pytest.fixture
def source(
    seeded_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> StatedSource:
    source = ready_source(seeded_connection, monkeypatch, tmp_path)
    source.load(organization(CONTRACT))
    return source


def _state(
    source: StatedSource,
    number: int,
    sets: dict[str, Iterable[str]],
    key: str = "",
    rights: str = PUBLIC,
) -> None:
    """One record of the organization that states the complete membership of these fields."""
    at = f"2026-02-{number:02d}T00:00:00Z"
    record = {**organization(CONTRACT), "fields": [stated("organization.name", "Example", at=at)]}
    if key:
        source.load(record, key=key)
    given = delivery(record, key, archive_id(f"sets-{number}{key}"))
    held = tuple(
        SetStatement(
            field_id=field_id,
            locator=f"/{field_id}",
            items=tuple(
                SetItem(
                    value=TextValue(text=value, language="und"),
                    locator=f"/{field_id}/{place}",
                    valid_from=STARTS if value == "Beta" else None,
                )
                for place, value in enumerate(values)
            ),
        )
        for field_id, values in sets.items()
    )
    source.deliver(given.model_copy(update={"statements": (), "sets": held, "rights": rights}))


def _company(payload: bytes, field_id: str) -> tuple[list[object], dict[str, int]]:
    """The values that the record of the organization holds, and the losses of the field."""
    (record,) = (item for item in read_records(payload, CONTRACT) if item["kn_id"] == ORG)
    values = [item["value"] for item in record["fields"] if item["field_id"] == field_id]
    losses = read_frame(payload).loss_report["items"]
    counts = {
        item["reason"]: item["count"]
        for item in losses
        if (item.get("kn_id"), item.get("field_id")) == (ORG, field_id)
    }
    return values, counts


def test_two_roles_of_one_record_reach_a_package_and_a_plan(source: StatedSource) -> None:
    _state(source, 1, {ROLE: BOTH, ALIAS: ["Alpha", "Beta", "Gamma"]})
    payload = exported(source.connection)
    assert exported(source.connection) == payload
    for field_id, stated_values, lost in ((ROLE, BOTH, 1), (ALIAS, ["Alpha", "Beta", "Gamma"], 2)):
        values, losses = _company(payload, field_id)
        assert len(values) == 1 and values[0] in stated_values
        assert losses == {SET_MEMBERS: lost}
    snapshot = read_snapshot(source.connection, "internal")
    (company,) = (item for item in snapshot.objects if item.kn_id == ORG)
    starts = {item.value: item.valid_from for item in company.readings if item.field_id == ALIAS}
    assert starts == {"Alpha": None, "Beta": "2025-01-01T00:00:00Z", "Gamma": None}
    roles = [item for item in company.readings if item.field_id == ROLE]
    assert sorted(str(item.value) for item in roles) == sorted(BOTH)
    assert len({item.claim_key for item in roles}) == 2
    (planned,) = (item for item in _plan(snapshot).objects if item.resource == "company")
    assert {item.field_id: item.after for item in planned.fields}[ROLE] == BOTH
    source.rebuilds_give(evidence_rows(source.connection))
    assert read_snapshot(source.connection, "internal").objects == snapshot.objects


def test_members_of_two_records_are_one_set_under_the_rights_of_each(source: StatedSource) -> None:
    _state(source, 1, {ALIAS: ["Alpha", "Beta"]}, "a")
    _state(source, 2, {ALIAS: ["Beta", "Hidden"]}, "b", PRIVATE)
    values, losses = _company(exported(source.connection), ALIAS)
    assert len(values) == 1 and losses == {SET_MEMBERS: 2}
    shared = exported(source.connection, SHARED)
    assert b"Hidden" not in shared
    values, losses = _company(shared, ALIAS)
    assert values[0] in {"Alpha", "Beta"} and losses[RIGHTS_REASON] >= 1
    # The first record replaces its own members only.
    _state(source, 3, {ALIAS: ["Delta"]}, "a")
    held = read_snapshot(source.connection, "internal")
    (company,) = (item for item in held.objects if item.kn_id == ORG)
    assert {item.value for item in company.readings if item.field_id == ALIAS} == {
        "Beta",
        "Delta",
        "Hidden",
    }
