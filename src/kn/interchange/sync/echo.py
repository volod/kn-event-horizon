"""Echo equality: a counterpart value that only re-represents KN's last write.

A counterpart stores what KN wrote in its own form. A number can come back with other trailing
zeros, as a JSON number, rounded to the counterpart's declared scale, or in another unit of the
same quantity. Text can come back with its whitespace trimmed or collapsed. Each of these is the
same value, so it confirms the binding and creates no claim. Rounding is an echo only when the
caller declares the counterpart's scale: without one, a coarser number could be a person's edit.
Unit conversion uses the exact engine unit table and its exact conversion. Any other kind keeps canonical JSON equality.
"""

from decimal import Decimal, InvalidOperation

from kn.engine.mapping.units import UNITS
from kn.interchange.ledger.keys import value_text

NUMBER_KINDS = frozenset({"decimal", "integer"})
TEXT_KINDS = frozenset({"enum", "text"})
_QUANTITY_KEYS = frozenset({"unit", "value"})
_HALF = Decimal(5)


def echoes(
    last_write: object,
    counterpart: object,
    *,
    value_kind: str | None,
    unit: str | None,
    scale: int | None,
) -> bool:
    """True when `counterpart` is KN's last write in the counterpart's representation."""
    if value_text(last_write) == value_text(counterpart):
        return True
    if value_kind in TEXT_KINDS:
        written = _words(last_write)
        return written is not None and written == _words(counterpart)
    if value_kind in NUMBER_KINDS:
        return _same_number(_number(last_write, unit), _number(counterpart, unit), scale)
    return False


def _same_number(left: Decimal | None, right: Decimal | None, scale: int | None) -> bool:
    if left is None or right is None:
        return False
    if left == right:
        return True
    if scale is None or scale < 0:
        return False
    step = Decimal(1).scaleb(-scale)
    try:
        on_scale = right.quantize(step) == right
    except InvalidOperation:
        return False
    return on_scale and abs(left - right) <= _HALF.scaleb(-scale - 1)


def _words(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    return " ".join(value.split())


def _number(value: object, unit: str | None) -> Decimal | None:
    if isinstance(value, dict):
        return _quantity(value, unit)
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return _finite(repr(value))
    if isinstance(value, str):
        return _finite(value.strip())
    return None


def _quantity(value: dict[object, object], unit: str | None) -> Decimal | None:
    if set(value) != _QUANTITY_KEYS or unit is None:
        return None
    number = _number(value["value"], None)
    symbol = value["unit"]
    if number is None or not isinstance(symbol, str):
        return None
    if symbol == unit:
        return number
    known = UNITS.get(symbol)
    if known is None or known.normalized != unit:
        return None
    try:
        return known.to_normalized(number)
    except ValueError:
        return None


def _finite(text: str) -> Decimal | None:
    try:
        number = Decimal(text)
    except InvalidOperation:
        return None
    return number if number.is_finite() else None
