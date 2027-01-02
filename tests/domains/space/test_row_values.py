"""Values that have no place in a typed column of the space tables."""

from decimal import Decimal
from typing import cast

import pytest
from sqlalchemy.engine import Connection

from kn.domains.space.row_values import column_value
from kn.domains.space.schema import TABLES
from kn.evidence.values import NumberValue
from kn.identity.state import State


def test_a_number_with_another_unit_than_its_column_is_refused() -> None:
    """A metric names its unit in another column, so a converted number would get the wrong one."""
    columns = {
        (table.name, field.name): field
        for table in TABLES
        for field in table.fields
        if field.logical == "number"
    }
    seconds = NumberValue(number=Decimal("0.05"), normalized_unit="s", conversion_rule="ms-to-s")
    plain = NumberValue(number=Decimal(50))
    connection = cast(Connection, None)  # A number needs no database.

    def stored(column: tuple[str, str], value: NumberValue) -> object:
        return column_value(connection, State(), columns[column], value)

    metric, delay = ("service_metric", "value_typical"), ("delivery_path_segment", "delay_s")
    assert (stored(metric, plain), stored(delay, seconds)) == (50, Decimal("0.05"))
    for column, value in ((metric, seconds), (delay, plain)):
        with pytest.raises(ValueError, match="unit"):
            stored(column, value)
