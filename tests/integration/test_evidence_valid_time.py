"""PostgreSQL claim reads at an explicit valid time keep the value still in force."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
import sqlalchemy as sa

from kn.evidence.asof import claims_as_of
from kn.evidence.model import Claim
from kn.evidence.policy import UpdatePolicy
from kn.evidence.ranking import Context
from kn.evidence.records import Time
from kn.evidence.selection import Subject, select
from kn.evidence.store import evidence_tables, record
from kn.evidence.values import NumberValue
from kn.review.model import digest
from tests.evidence.fixtures import VERSION_2, claim, evidence
from tests.evidence.selection_fixtures import POLICY
from tests.integration.harness import IntegrationDatabase, ScratchSchemas
from tests.sample_keys import archive_id

Tables = dict[str, sa.Table]
JAN = datetime(2026, 1, 1, tzinfo=UTC)
FEB = datetime(2026, 2, 1, tzinfo=UTC)
MAR = datetime(2026, 3, 1, tzinfo=UTC)
APR = datetime(2026, 4, 1, tzinfo=UTC)
MID_FEB = datetime(2026, 2, 15, tzinfo=UTC)
MID_MAR = datetime(2026, 3, 15, tzinfo=UTC)
MID_APR = datetime(2026, 4, 15, tzinfo=UTC)
VERSION_3 = digest(["version", 3])
VERSION_4 = digest(["version", 4])


@pytest.fixture
def evidence_db(
    integration_database: IntegrationDatabase, scratch_schemas: ScratchSchemas
) -> Iterator[tuple[sa.Engine, Tables]]:
    tables = evidence_tables(scratch_schemas.schema("evidence_valid_time"))
    model = next(iter(tables.values())).metadata
    engine = sa.create_engine("postgresql+psycopg://", creator=integration_database.connect)
    with engine.begin() as connection:
        model.create_all(connection)
    try:
        yield engine, tables
    finally:
        with engine.begin() as connection:
            model.drop_all(connection)
        engine.dispose()


def _at(instant: datetime) -> Time:
    return Time(at=instant, precision="month")


def _first() -> Claim:
    recorded = JAN + timedelta(minutes=1)
    return claim(
        valid_from=_at(JAN),
        observed_at=JAN,
        recorded_at=recorded,
        evidence=evidence(fetched_at=JAN, recorded_at=recorded),
    )


def _successor(previous: Claim, *, recorded: datetime, fetch: str, **changes: object) -> Claim:
    stamped = recorded + timedelta(minutes=1)
    changes.setdefault("source_version_id", VERSION_2)
    return claim(
        change_kind="changed",
        supersedes=previous.key,
        original_value="1300 kg",
        value=NumberValue(number=Decimal("1300"), normalized_unit="kg", conversion_rule="identity"),
        observed_at=recorded,
        recorded_at=stamped,
        evidence=evidence(fetch_id=archive_id(fetch), fetched_at=recorded, recorded_at=stamped),
        **changes,
    )


def _keys(
    engine: sa.Engine,
    tables: Tables,
    rows: list[Claim],
    valid: datetime | None,
    known: datetime | None = None,
) -> list[str]:
    with engine.connect() as connection, connection.begin() as transaction:
        record(connection, rows, tables)
        found = [
            row["claim_key"]
            for row in connection.execute(claims_as_of(tables["claims"], known, valid)).mappings()
        ]
        transaction.rollback()
    return found


def test_claims_as_of_keeps_a_scheduled_predecessor_until_the_change_starts(
    evidence_db: tuple[sa.Engine, Tables],
) -> None:
    engine, tables = evidence_db
    first = _first()
    second = _successor(
        first, recorded=FEB, fetch="fetch-2", revision_kind="scheduled", valid_from=_at(MAR)
    )
    rows = [first, second]
    assert _keys(engine, tables, rows, MID_FEB) == [first.key]
    assert _keys(engine, tables, rows, MID_MAR) == [second.key]
    assert _keys(engine, tables, rows, None) == [second.key]
    assert _keys(engine, tables, rows, MID_MAR, known=JAN + timedelta(days=10)) == [first.key]


def test_claims_as_of_applies_a_correction_and_a_postponed_schedule(
    evidence_db: tuple[sa.Engine, Tables],
) -> None:
    engine, tables = evidence_db
    first = _first()
    moved = _successor(
        first, recorded=FEB, fetch="fetch-2", revision_kind="correction", valid_from=_at(MAR)
    )
    scheduled = _successor(
        first, recorded=FEB, fetch="fetch-2", revision_kind="scheduled", valid_from=_at(MAR)
    )
    postponed = _successor(
        scheduled,
        recorded=FEB + timedelta(days=10),
        fetch="fetch-3",
        revision_kind="correction",
        source_version_id=VERSION_3,
        valid_from=_at(APR),
    )
    assert _keys(engine, tables, [first, moved], MID_FEB) == []
    history = [first, scheduled, postponed]
    assert _keys(engine, tables, history, MID_MAR) == [first.key]
    assert _keys(engine, tables, history, MID_APR) == [postponed.key]


def test_claims_as_of_and_select_agree_on_a_schedule_with_two_corrections(
    evidence_db: tuple[sa.Engine, Tables],
) -> None:
    engine, tables = evidence_db
    first = _first()
    scheduled = _successor(
        first, recorded=FEB, fetch="fetch-2", revision_kind="scheduled", valid_from=_at(MAR)
    )
    postponed = _successor(
        scheduled,
        recorded=FEB + timedelta(days=5),
        fetch="fetch-3",
        revision_kind="correction",
        source_version_id=VERSION_3,
        valid_from=_at(APR),
    )
    backdated = _successor(
        scheduled,
        recorded=FEB + timedelta(days=9),
        fetch="fetch-4",
        revision_kind="correction",
        source_version_id=VERSION_4,
        valid_from=_at(JAN),
    )
    history = [first, scheduled, postponed, backdated]
    known = max(item.recorded_at for item in history)
    rule = UpdatePolicy.model_validate(POLICY)
    for instant in (MID_FEB, MID_MAR, MID_APR):
        read = _keys(engine, tables, history, instant)
        chosen = select(Subject.of(first), history, rule, Context(), known, valid_time=instant)
        evaluated = [] if chosen is None else sorted(item.claim_key for item in chosen.explained)
        assert read == evaluated, instant
    assert _keys(engine, tables, history, MID_FEB) == [backdated.key]


def test_claims_as_of_and_select_agree_on_a_late_value_before_a_scheduled_change(
    evidence_db: tuple[sa.Engine, Tables],
) -> None:
    """The late value was in force before the change that was recorded first."""
    engine, tables = evidence_db
    first = _first()
    scheduled = _successor(
        first, recorded=FEB, fetch="fetch-3", revision_kind="scheduled", valid_from=_at(MAR)
    )
    late = _successor(
        first,
        recorded=FEB + timedelta(days=5),
        fetch="fetch-2",
        precedes=scheduled.key,
        source_version_id=VERSION_3,
        valid_from=_at(FEB),
    )
    history = [first, scheduled, late]
    known = late.recorded_at
    rule = UpdatePolicy.model_validate(POLICY)
    for instant, current in ((MID_FEB, late), (MID_MAR, scheduled), (None, scheduled)):
        assert _keys(engine, tables, history, instant) == [current.key], instant
        chosen = select(Subject.of(first), history, rule, Context(), known, valid_time=instant)
        assert chosen is not None and [item.claim_key for item in chosen.explained] == [current.key]
    # Before the late value arrived, the first one held until the change.
    assert _keys(engine, tables, history, MID_FEB, known=scheduled.recorded_at) == [first.key]


@pytest.mark.parametrize("late_kind", [None, "scheduled"])
def test_claims_as_of_and_select_agree_on_a_late_value_before_a_correction(
    evidence_db: tuple[sa.Engine, Tables], late_kind: str | None
) -> None:
    """The newest value arrived before a value, or a change from March, that stands before it."""
    engine, tables = evidence_db
    first = _first()
    newest = _successor(
        first, recorded=FEB + timedelta(days=5), fetch="fetch-3", valid_from=_at(APR)
    )
    late = _successor(
        first,
        recorded=FEB + timedelta(days=5),
        fetch="fetch-2",
        source_version_id=VERSION_3,
        precedes=newest.key,
        valid_from=_at(MAR),
        revision_kind=late_kind,
    )
    history = [first, newest, late]
    known = max(item.recorded_at for item in history)
    rule = UpdatePolicy.model_validate(POLICY)
    for instant in (MID_FEB, MID_MAR, MID_APR):
        read = _keys(engine, tables, history, instant)
        chosen = select(Subject.of(first), history, rule, Context(), known, valid_time=instant)
        evaluated = [] if chosen is None else sorted(item.claim_key for item in chosen.explained)
        assert read == evaluated, instant
    # A correction is known to be right at once. The change that it corrects never starts in March.
    held = [first.key] if late_kind else []
    assert _keys(engine, tables, history, MID_MAR) == held
    assert _keys(engine, tables, history, MID_APR) == [newest.key]
