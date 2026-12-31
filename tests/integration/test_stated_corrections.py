"""Corrections of an ordinary source keep a person's decision, and need the claim before them."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy.engine import Connection

from kn.contracts.registry import registered_contracts
from kn.evidence.read import claims
from kn.evidence.store import evidence_tables
from kn.evidence.values import TextValue
from kn.identity.journal import Journal
from kn.identity.tracking.claims import MissingPredecessor
from kn.identity.tracking.writer import SqlClaims
from kn.review.facts import refresh
from kn.review.queue import items
from kn.review.queue_store import submit
from kn.review.targets import ContractResolver
from tests.integration.stated_records import organization, stated
from tests.integration.stated_source import (
    CONTRACT,
    Record,
    StatedSource,
    evidence_rows,
    exported_records,
    ready_source,
)
from tests.integration.test_review_queue import ACTOR, request
from tests.interchange.builders import ORG

DATES = ("2026-03-01T00:00:00Z", "2026-03-02T00:00:00Z", "2026-03-03T00:00:00Z")
REVIEWED = datetime(2026, 3, 4, tzinfo=UTC)
NAMES = ("Alpha Instruments", "Beta Instruments", "Gamma Instruments")


@pytest.fixture
def source(
    seeded_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> StatedSource:
    return ready_source(seeded_connection, monkeypatch, tmp_path)


def _named(name: str, at: str) -> Record:
    return {**organization(CONTRACT), "fields": [stated("organization.name", name, at=at)]}


def _current_name(connection: Connection) -> object:
    (found,) = (item for item in exported_records(connection) if item.get("kn_id") == ORG)
    return [
        field["value"]
        for field in found["fields"]
        if field["field_id"] == "organization.name" and "value" in field
    ]


@pytest.mark.parametrize("dates", [(1, 2, 0), (0, 1, 2)])
def test_a_decision_survives_a_correction_dated_before_the_reviewed_values(
    source: StatedSource, dates: tuple[int, ...]
) -> None:
    # Two records of the source name one organization, and the third fetch corrects the first.
    for key, name, date in list(zip(("a", "b", "a"), NAMES, dates, strict=True))[:2]:
        source.load(_named(name, DATES[date]), key=key)
    _accept(source, NAMES[1])
    assert _current_name(source.connection) == [NAMES[1]]
    source.load(_named(NAMES[2], DATES[dates[2]]), key="a")
    assert _current_name(source.connection) == [NAMES[1]]
    source.rebuilds_give(evidence_rows(source.connection))
    assert _current_name(source.connection) == [NAMES[1]]


def _accept(source: StatedSource, name: str) -> None:
    connection, journal = source.connection, Journal(source.data)
    resolver = ContractResolver.registered(registered_contracts())
    found = items(connection, resolver, journal).values()
    (item,) = (value for value in found if len(value.candidates) == 2)
    (chosen,) = (
        claim.key
        for claim in claims(connection, evidence_tables())
        if isinstance(claim.value, TextValue) and claim.value.text == name
    )
    review = request(item, chosen, at=REVIEWED)
    submit(
        connection,
        source.data,
        "fixture",
        resolver,
        review,
        lambda: ACTOR,
        lambda: review.performed_at,
    )
    refresh(connection, journal, registered_contracts())


def test_a_correction_without_the_previous_claim_is_refused(
    source: StatedSource, monkeypatch: pytest.MonkeyPatch
) -> None:
    source.load(_named(NAMES[0], DATES[0]))
    stored = evidence_rows(source.connection)
    monkeypatch.setattr(SqlClaims, "stored_claims", lambda *_: ())
    with pytest.raises(MissingPredecessor), source.connection.begin_nested():
        source.load(_named(NAMES[1], DATES[1]))
    assert evidence_rows(source.connection) == stored
