"""The value of a typed column from a claim value, and the null rules of a whole row.

A value that does not fit its column raises `ValueError`, so it is reported and never rounded,
guessed or stored under another meaning.
"""

from collections.abc import Callable, Collection, Mapping
from decimal import Decimal
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection
from sqlalchemy.exc import DBAPIError

from kn.contracts.physical import EXACTLY_ONE
from kn.contracts.sqlalchemy import INTEGER_MAX, INTEGER_MIN, Geometry
from kn.domains.space.emit import SRID
from kn.domains.space.keys import is_reference
from kn.domains.space.model import Field, Table
from kn.evidence.values import (
    BooleanValue,
    ConceptValue,
    DateValue,
    Missing,
    NumberValue,
    ObjectValue,
    TextValue,
    Value,
)
from kn.identity.state import State
from kn.instants import utc
from kn.partial_dates import is_partial_date

# Reports why a table has no row, or an empty column, for a source record or an object.
type Refuse = Callable[[Table, str, Collection[str]], None]
_MISFIT = "the value does not fit its column"


def column_value(connection: Connection, state: State, field: Field, value: Value) -> Any:
    """The native value of a column. A stated absence is null."""
    if isinstance(value, Missing):
        return None
    if is_reference(field):
        return standing(state, value)
    match field.logical:
        case "string":
            return _text(connection, field, value)
        case "number" | "integer":
            return _number(field, value)
        case "boolean" if isinstance(value, BooleanValue):
            return value.boolean
        case "timestamp" if isinstance(value, TextValue):
            return utc(value.text)
    raise ValueError(_MISFIT)


def standing(state: State, value: Value) -> str:
    """The object that stands for the stated one. A split object keeps the stated KN ID."""
    if not isinstance(value, ObjectValue):
        raise ValueError(_MISFIT)
    found = state.resolve(value.kn_id)
    return found[0] if len(found) == 1 else value.kn_id


def _text(connection: Connection, field: Field, value: Value) -> str:
    match value:
        case TextValue():
            text = value.text
        case ConceptValue():
            text = value.concept
        case DateValue() if field.partial_date:
            text = value.date
        case _:
            raise ValueError(_MISFIT)
    if field.spatial:
        return _shape(connection, field.spatial, text)
    if (field.enum and text not in field.enum) or (
        field.partial_date and not is_partial_date(text)
    ):
        raise ValueError(_MISFIT)
    return text


def _number(field: Field, value: Value) -> Decimal | int:
    if not isinstance(value, NumberValue):
        raise ValueError(_MISFIT)
    if field.unit is not None and value.normalized_unit != field.unit[1]:
        raise ValueError("the value has another unit than its column")
    if field.logical == "number":
        return value.number
    if value.number != value.number.to_integral_value():
        raise ValueError(_MISFIT)
    if not INTEGER_MIN <= value.number <= INTEGER_MAX:
        raise ValueError(_MISFIT)
    return int(value.number)


def _shape(connection: Connection, geometry_type: str, text: str) -> str:
    """A shape that PostGIS reads as the declared type. PostGIS alone decides what is valid."""
    stated = text if text.upper().startswith("SRID=") else f"SRID={SRID};{text}"
    shape = sa.cast(sa.literal(stated), Geometry(geometry_type, SRID))
    try:
        with connection.begin_nested():
            valid = connection.scalar(sa.select(sa.func.ST_IsValid(shape)))
    except DBAPIError:
        valid = False
    if not valid:
        raise ValueError("PostGIS refuses the shape")
    return stated


def broken_rules(table: Table, row: Mapping[str, Any]) -> list[tuple[str, ...]]:
    """The fields of each null rule that a row breaks, and each required field without a value."""
    broken: list[tuple[str, ...]] = [
        (field.name,) for field in table.fields if field.required and row.get(field.name) is None
    ]
    for _, rule, names in table.presence:
        present = sum(row.get(name) is not None for name in names)
        if present != 1 if rule == EXACTLY_ONE else present not in {0, len(names)}:
            broken.append(names)
    return broken
