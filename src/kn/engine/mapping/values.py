"""Convert one native value to the typed claim value its mapping declares.

A value the engine cannot read exactly raises `ValueError`; the record is then quarantined.
Nothing is coerced to a default: an unknown number never becomes zero, and a native code without
a reviewed mapping stays the exact string the source stated.
"""

from decimal import Decimal, InvalidOperation
from re import fullmatch
from typing import Literal

from kn.contracts.sqlalchemy import PARTIAL_DATE
from kn.engine.mapping.units import Unit
from kn.evidence.values import (
    BooleanValue,
    ConceptValue,
    DateValue,
    NumberValue,
    TextValue,
    Value,
)

type ValueKind = Literal["text", "number", "boolean", "date", "concept"]
# A native code that has no reviewed concept mapping keeps its text without a language.
CODE_LANGUAGE = "zxx"
_BOOLEANS = {"true": True, "false": False}


def native_text(value: object) -> str:
    """Text and integers are read as text; other JSON values are not text."""
    if isinstance(value, bool) or not isinstance(value, str | int):
        raise ValueError("value_invalid")
    return str(value)


def native_number(value: object) -> Decimal:
    """An exact decimal from a JSON number or numeric text; booleans are not numbers."""
    if isinstance(value, bool):
        raise ValueError("value_invalid")
    try:
        if isinstance(value, int | Decimal):
            number = Decimal(value)
        elif isinstance(value, float):
            number = Decimal(repr(value))
        elif isinstance(value, str):
            number = Decimal(value.strip())
        else:
            raise ValueError("value_invalid")
    except InvalidOperation:
        raise ValueError("value_invalid") from None
    if not number.is_finite():
        raise ValueError("value_invalid")
    return number


def typed_value(
    kind: ValueKind,
    value: object,
    *,
    language: str,
    unit: Unit | None = None,
    codes: dict[str, str] | None = None,
) -> Value:
    match kind:
        case "text":
            return TextValue(text=native_text(value), language=language)
        case "number":
            number = native_number(value)
            return unit.convert(number) if unit is not None else NumberValue(number=number)
        case "boolean":
            if isinstance(value, bool):
                return BooleanValue(boolean=value)
            if isinstance(value, str) and value.strip().lower() in _BOOLEANS:
                return BooleanValue(boolean=_BOOLEANS[value.strip().lower()])
            raise ValueError("value_invalid")
        case "date":
            text = native_text(value)
            if not fullmatch(PARTIAL_DATE, text):
                raise ValueError("value_invalid")
            return DateValue(date=text)
        case "concept":
            code = native_text(value)
            concept = (codes or {}).get(code)
            if concept is None:
                return TextValue(text=code, language=CODE_LANGUAGE)
            return ConceptValue(concept=concept)
