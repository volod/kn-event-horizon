"""One InvenTree value in the form that the interchange contract and the exchange ledger use.

`None` means that InvenTree states the field empty. A value that does not fit the field raises
`ValueError`. Nothing is rounded, and an unknown number never becomes zero.
"""

from decimal import Decimal
from math import isfinite

from kn.contracts.model import decimal_text
from kn.engine.mapping.units import UNITS
from kn.engine.mapping.values import native_number, native_text
from kn.identity.tracking.mapping import is_empty
from kn.interchange.inventree.imports.times import Clock
from kn.interchange.model import FieldSpec

type Wire = str | int | bool | dict[str, object] | None
_BOOLEANS = {"true": True, "false": False}


def wire_value(value: object, spec: FieldSpec, clock: Clock, unit: str | None = None) -> Wire:
    """`clock` reads a time without an offset, and `unit` is the symbol that InvenTree states beside
    a number of a quantity field."""
    if spec.value_kind == "json" and isinstance(value, dict):
        # An empty object is a value: a condition set without a condition.
        return {str(name): json_value(item) for name, item in value.items()}
    if is_empty(value):
        return None
    if spec.value_kind == "boolean":
        return _boolean(value)
    if spec.value_kind in {"integer", "decimal"}:
        return _number(native_number(value), spec, unit)
    if spec.value_kind == "timestamp":
        return clock.exact(value).isoformat().replace("+00:00", "Z")
    text = native_text(value)
    if spec.value_kind == "enum" and text not in spec.enum:
        raise ValueError("enum")
    if spec.value_kind not in {"text", "enum", "date", "concept"}:
        raise ValueError("value kind")
    return text


def json_value(value: object) -> object:
    """A parsed answer as plain JSON. A number that a float cannot hold exactly becomes its text."""
    if isinstance(value, dict):
        return {str(name): json_value(item) for name, item in value.items()}
    if isinstance(value, list):
        return [json_value(item) for item in value]
    if isinstance(value, Decimal):
        number = float(value)
        exact = isfinite(number) and Decimal(repr(number)) == value
        return number if exact else str(value)
    return value


def _boolean(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().lower() in _BOOLEANS:
        return _BOOLEANS[value.strip().lower()]
    raise ValueError("boolean")


def _number(number: Decimal, spec: FieldSpec, unit: str | None) -> str | int:
    if spec.value_kind == "integer":
        if number != number.to_integral_value():
            raise ValueError("integer")
        return int(number)
    if spec.unit is not None:
        known = UNITS.get(unit or "")
        if known is None or known.normalized != spec.unit:
            raise ValueError("unit")
        number = known.to_normalized(number)
    return decimal_text(number)
