"""One InvenTree value in the form that the interchange contract and the exchange ledger use.

`None` means that InvenTree states the field empty. A value that does not fit the field raises
`ValueError`. Nothing is rounded, and an unknown number never becomes zero.
"""

from datetime import UTC
from decimal import Decimal

from kn.contracts.model import decimal_text
from kn.engine.mapping.units import UNITS
from kn.engine.mapping.values import native_number, native_text
from kn.identity.tracking.mapping import is_empty
from kn.interchange.inventree.imports.pages import updated_at
from kn.interchange.model import FieldSpec

type Wire = str | int | bool | None
_BOOLEANS = {"true": True, "false": False}


def wire_value(value: object, spec: FieldSpec, unit: str | None = None) -> Wire:
    """`unit` is the symbol that InvenTree states beside a number of a quantity field."""
    if is_empty(value):
        return None
    if spec.value_kind == "boolean":
        return _boolean(value)
    if spec.value_kind in {"integer", "decimal"}:
        return _number(native_number(value), spec, unit)
    if spec.value_kind == "timestamp":
        stated = updated_at(value)
        if stated is None:
            raise ValueError("timestamp")
        return stated.astimezone(UTC).isoformat().replace("+00:00", "Z")
    text = native_text(value)
    if spec.value_kind == "enum" and text not in spec.enum:
        raise ValueError("enum")
    if spec.value_kind not in {"text", "enum", "date"}:
        raise ValueError("value kind")
    return text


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
        number = number * known.factor + known.offset
    return decimal_text(number)
