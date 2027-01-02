"""PostgreSQL enforces the supply contract: identity keys, required breaks and one claim per row."""

from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from kn.supply.contract import supply_tables
from kn.supply.objects import fact_digest
from kn.supply.store import write
from tests.integration.harness import IntegrationDatabase, ScratchSchemas
from tests.supply.fixtures import (
    MAKER,
    OTHER_MAKER,
    OTHER_PART,
    PART,
    T0,
    offers,
    one_of_each,
    packaging_variants,
    part,
    price,
    stock,
)

pytestmark = pytest.mark.integration
Tables = dict[str, sa.Table]
SPARE = "kn:0193a6f8-0000-7000-8000-000000000022"


@pytest.fixture
def supply_db(
    integration_database: IntegrationDatabase, scratch_schemas: ScratchSchemas
) -> Iterator[tuple[sa.Engine, Tables]]:
    tables = supply_tables(scratch_schemas.schema("supply_model"))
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


def test_rows_are_idempotent_and_projections_refresh(supply_db: tuple[sa.Engine, Tables]) -> None:
    engine, tables = supply_db
    rows = one_of_each()
    with engine.begin() as connection:
        assert write(connection, rows, tables) == len(rows)
        assert write(connection, rows, tables) == 0
        later = part().model_copy(update={"projected_at": T0 + timedelta(days=1)})
        assert write(connection, [later], tables) == 0, "the same facts keep their row"
        refreshed = later.model_copy(
            update={"series": "BMI2 Gen2", "fact_digest": fact_digest(["v2"])}
        )
        assert write(connection, [refreshed], tables) == 1
        stored = connection.execute(
            sa.select(tables["manufacturer_parts"].c.series).where(
                tables["manufacturer_parts"].c.kn_id == PART
            )
        ).scalar_one()
        assert stored == "BMI2 Gen2"
    # A rerun recorded later keeps the first-seen row: recorded_at is outside the key.
    rerun = price().model_copy(update={"recorded_at": T0 + timedelta(days=2)})
    with engine.begin() as connection:
        assert write(connection, [rerun], tables) == 0


def test_one_mpn_from_two_manufacturers_is_two_parts(supply_db: tuple[sa.Engine, Tables]) -> None:
    engine, tables = supply_db
    with engine.begin() as connection:
        write(
            connection,
            [part(PART, MAKER, "BMI270"), part(OTHER_PART, OTHER_MAKER, "BMI270")],
            tables,
        )
        count = connection.execute(
            sa.select(sa.func.count()).select_from(tables["manufacturer_parts"])
        ).scalar_one()
        assert count == 2
    duplicate = part(SPARE, MAKER, "bmi270").row()
    assert "manufacturer_parts_identity_idx" in _refused(
        engine, tables["manufacturer_parts"], duplicate
    )


def test_packaging_variants_count_one_part(supply_db: tuple[sa.Engine, Tables]) -> None:
    engine, tables = supply_db
    variants, offered = tables["orderable_variants"], tables["supplier_offers"]
    with engine.begin() as connection:
        write(connection, [part(), *packaging_variants(), *offers()], tables)
        query = sa.select(
            sa.func.count(sa.distinct(variants.c.kn_id)),
            sa.func.count(sa.distinct(offered.c.kn_id)),
            sa.func.count(sa.distinct(variants.c.part_kn_id)),
        ).select_from(offered.join(variants, offered.c.variant_kn_id == variants.c.kn_id))
        assert tuple(connection.execute(query).one()) == (2, 2, 1)


@pytest.mark.parametrize("missing", ["quantity", "currency", "observed_at"])
def test_a_price_break_without_its_required_parts_is_refused(
    supply_db: tuple[sa.Engine, Tables], missing: str
) -> None:
    engine, tables = supply_db
    row = {**price().row(), missing: None}
    assert "not-null" in _refused(engine, tables["price_observations"], row)


def test_stock_readings_accumulate_as_a_series(supply_db: tuple[sa.Engine, Tables]) -> None:
    engine, tables = supply_db
    readings = [stock(1200, T0), stock(900, T0 + timedelta(hours=2))]
    with engine.begin() as connection:
        assert write(connection, readings, tables) == 2
        table = tables["stock_observations"]
        stored = connection.execute(
            sa.select(table.c.quantity).order_by(table.c.observed_at)
        ).scalars()
        assert list(stored) == [1200, 900]


@pytest.mark.parametrize(
    ("changes", "constraint"),
    [
        ({"raw_value": "0"}, "value_or_reason_presence"),
        ({"missing_reason": None}, "value_or_reason_presence"),
        ({"missing_reason": "forgotten"}, "missing_reason_enum"),
        ({"value_min": 0}, "reason_alone_presence"),
        ({"value_typ": 0}, "reason_alone_presence"),
        ({"value_max": 0}, "reason_alone_presence"),
        ({"value_text": "none"}, "reason_alone_presence"),
        ({"unit": "V"}, "reason_alone_presence"),
        ({"normalized_unit": "V", "conversion_rule": "identity"}, "reason_alone_presence"),
    ],
)
def test_postgresql_refuses_a_missing_value_beside_a_value(
    supply_db: tuple[sa.Engine, Tables], changes: dict[str, Any], constraint: str
) -> None:
    engine, tables = supply_db
    row = next(item.row() for item in one_of_each() if item.row().get("missing_reason"))
    table = tables["parameter_observations"]
    assert constraint in _refused(engine, table, {**row, **changes})
    with engine.begin() as connection:
        connection.execute(table.insert().values(**row))


@pytest.mark.parametrize(
    ("table", "changes", "constraint"),
    [
        ("compliance_declarations", {"lead_free": True}, "one_declaration_presence"),
        ("trade_declarations", {"country_of_origin": "MY"}, "one_declaration_presence"),
        ("parameter_observations", {"conversion_rule": None}, "unit_conversion_presence"),
        ("stock_observations", {"kind": "warehouse"}, "kind_enum"),
        ("document_references", {"notice_kind": None}, "notice_presence"),
        ("lifecycle_declarations", {"effective_date": "Q3 2026"}, "effective_date"),
    ],
)
def test_postgresql_checks_each_row_shape(
    supply_db: tuple[sa.Engine, Tables], table: str, changes: dict[str, Any], constraint: str
) -> None:
    engine, tables = supply_db
    row = next(
        item.row()
        for item in one_of_each()
        if table == item.TABLE and (table != "document_references" or item.row()["notice_id"])
    )
    assert constraint in _refused(engine, tables[table], {**row, **changes})
