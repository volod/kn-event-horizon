"""PostgreSQL enforces canonical space presence, enums and separate-field fixtures."""

from collections.abc import Iterator
from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from kn.domains.space.contract import space_tables
from kn.domains.space.fixtures import one_of_each
from kn.domains.space.store import write
from tests.integration.harness import IntegrationDatabase, ScratchSchemas
from tests.sample_keys import sample_key

pytestmark = pytest.mark.integration
Tables = dict[str, sa.Table]


@pytest.fixture
def space_db(
    integration_database: IntegrationDatabase, scratch_schemas: ScratchSchemas
) -> Iterator[tuple[sa.Engine, Tables]]:
    tables = space_tables(scratch_schemas.schema("space_model"))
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


def _refused(engine: sa.Engine, table: sa.Table, row: dict[str, Any]) -> str:
    with pytest.raises(IntegrityError) as error, engine.begin() as connection:
        connection.execute(table.insert().values(**row))
    return str(error.value.orig)


def test_fixture_rows_insert_and_repeat_as_a_no_op(space_db: tuple[sa.Engine, Tables]) -> None:
    engine, tables = space_db
    rows = one_of_each()
    with engine.begin() as connection:
        assert write(connection, rows, tables) == len(rows)
        assert write(connection, rows, tables) == 0
        for name, row in rows:
            stored = connection.execute(sa.select(tables[name])).mappings().one()
            for key, value in row.items():
                if key == "geometry" and value is not None:
                    continue
                assert stored[key] == value, f"{name}.{key}"


def test_planned_and_actual_launch_times_cannot_share_a_partial_pair(
    space_db: tuple[sa.Engine, Tables],
) -> None:
    engine, tables = space_db
    row = dict(next(item for name, item in one_of_each() if name == "launch_event"))
    row["scheduled_precision"] = None
    message = _refused(engine, tables["launch_event"], row)
    assert "scheduled_pair" in message


def test_payload_identity_requires_exactly_one_spacecraft_or_manifest_entry(
    space_db: tuple[sa.Engine, Tables],
) -> None:
    engine, tables = space_db
    row = dict(next(item for name, item in one_of_each() if name == "launch_payload"))
    row["manifest_entry"] = "unresolved"
    message = _refused(engine, tables["launch_payload"], row)
    assert "payload_identity" in message


def test_recurring_tariff_amount_requires_its_cadence(
    space_db: tuple[sa.Engine, Tables],
) -> None:
    engine, tables = space_db
    row = dict(next(item for name, item in one_of_each() if name == "tariff_observation"))
    row["recurring_cadence"] = None
    message = _refused(engine, tables["tariff_observation"], row)
    assert "recurring_pair" in message


def test_maturity_stage_refuses_a_commercial_value(space_db: tuple[sa.Engine, Tables]) -> None:
    engine, tables = space_db
    row = dict(next(item for name, item in one_of_each() if name == "maturity_assessment"))
    row["stage"] = "commercial"
    message = _refused(engine, tables["maturity_assessment"], row)
    assert "stage" in message


def test_a_changed_row_under_a_stored_key_is_refused_not_dropped(
    space_db: tuple[sa.Engine, Tables],
) -> None:
    engine, tables = space_db
    tariff = dict(next(item for name, item in one_of_each() if name == "tariff_observation"))
    with engine.begin() as connection:
        assert write(connection, [("tariff_observation", tariff)], tables) == 1
    changed = {**tariff, "recurring_amount": Decimal("60")}
    with pytest.raises(ValueError, match="different content"), engine.begin() as connection:
        write(connection, [("tariff_observation", changed)], tables)
    with engine.connect() as connection:
        stored = connection.execute(sa.select(tables["tariff_observation"])).mappings().one()
    assert stored["recurring_amount"] == tariff["recurring_amount"]


def test_a_stored_geometry_repeats_as_a_no_op_and_a_moved_point_is_refused(
    space_db: tuple[sa.Engine, Tables],
) -> None:
    engine, tables = space_db
    facility = dict(next(item for name, item in one_of_each() if name == "facility"))
    facility["geometry"] = "SRID=4326;POINT(30.5234 50.4501)"
    with engine.begin() as connection:
        assert write(connection, [("facility", facility)], tables) == 1
        assert write(connection, [("facility", facility)], tables) == 0
    moved = {**facility, "geometry": "SRID=4326;POINT(24.0297 49.8397)"}
    with pytest.raises(ValueError, match="different content"), engine.begin() as connection:
        write(connection, [("facility", moved)], tables)


def test_a_forecast_and_an_observation_of_one_interval_stay_separate_rows(
    space_db: tuple[sa.Engine, Tables],
) -> None:
    engine, tables = space_db
    observed = dict(
        next(item for name, item in one_of_each() if name == "space_weather_observation")
    )
    observed.update(kind="observed", value_or_level="G1")
    forecast = {
        **observed,
        "observation_id": sample_key("weather", "forecast-1"),
        "kind": "forecast",
        "value_or_level": "G3",
    }
    later = {
        **forecast,
        "observation_id": sample_key("weather", "forecast-2"),
        "issue_time": observed["issue_time"] + timedelta(hours=12),
        "value_or_level": "G2",
    }
    rows = [("space_weather_observation", row) for row in (observed, forecast, later)]
    with engine.begin() as connection:
        assert write(connection, rows, tables) == 3
        stored = connection.execute(
            sa.select(tables["space_weather_observation"].c.value_or_level)
        ).scalars()
        assert sorted(stored) == ["G1", "G2", "G3"]
    twin = {**later, "observation_id": sample_key("weather", "forecast-3")}
    message = _refused(engine, tables["space_weather_observation"], twin)
    assert "space_weather_observation_issue_idx" in message
