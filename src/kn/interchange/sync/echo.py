"""Echo equality: a counterpart value that only re-represents KN's last write.

A counterpart stores what KN wrote in its own form. A number can come back with other trailing
zeros, as a JSON number, rounded to the counterpart's declared scale, or in another unit of the
same quantity. Text can come back with its whitespace trimmed or collapsed. Each of these is the
same value, so it confirms the binding and creates no claim. The numbers inside a JSON value compare
in the same way, so 298 and 298.0 are one. Rounding is an echo only when the
caller declares the counterpart's scale: without one, a coarser number could be a person's edit.
Unit conversion uses the exact engine unit table and its exact conversion, and the scale test
reads digits and compares the exact difference, so no decision depends on the decimal context.
Any other kind keeps canonical JSON equality.
"""

from decimal import Decimal, InvalidOperation

from kn.contracts.model import within_tolerance
from kn.engine.mapping.units import UNITS
from kn.interchange.ledger.keys import value_text

NUMBER_KINDS = frozenset({"decimal", "integer"})
TEXT_KINDS = frozenset({"enum", "text", "concept"})
_QUANTITY_KEYS = frozenset({"unit", "value"})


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
    return value_kind == "json" and _same_json(last_write, counterpart)


def _same_json(left: object, right: object) -> bool:
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(
            _same_json(value, right[name]) for name, value in left.items()
        )
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(map(_same_json, left, right))
    # True equals 1 in Python and not in JSON.
    if isinstance(left, bool) or isinstance(right, bool):
        return left is right
    return left == right


def _same_number(left: Decimal | None, right: Decimal | None, scale: int | None) -> bool:
    if left is None or right is None:
        return False
    if left == right:
        return True
    if scale is None or scale < 0 or not _on_scale(right, scale):
        return False
    try:
        # Half a unit of the declared scale, built from its digits without a context.
        return within_tolerance(left, right, Decimal((0, (5,), -scale - 1)))
    except (InvalidOperation, ValueError):
        return False


def _on_scale(number: Decimal, scale: int) -> bool:
    """No nonzero digit past `scale` fractional places, read from the digits."""
    if number.is_zero():
        return True
    _, digits, exponent = number.as_tuple()
    trailing_zeros = len(digits) - len("".join(map(str, digits)).rstrip("0"))
    return isinstance(exponent, int) and exponent + trailing_zeros >= -scale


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
