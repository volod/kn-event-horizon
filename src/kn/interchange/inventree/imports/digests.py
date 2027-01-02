"""The digest of one listed object as far as KN reads it. Fields outside the adapter do not count."""

from collections.abc import Iterator, Mapping
from decimal import Decimal

from kn.contracts.model import decimal_text
from kn.interchange.inventree.imports.pages import Native
from kn.interchange.inventree.imports.scope import MANUFACTURER_PART, PART
from kn.interchange.inventree.mapping import ResourceMapping
from kn.review.model import digest


def object_digest(mapping: ResourceMapping, native: Native) -> str:
    read = {name: _text(native[name]) for name in sorted(_natives(mapping)) if name in native}
    return digest(read)


def has_changed(
    mapping: ResourceMapping, listed: Mapping[str, Native], known: Mapping[str, str] | None
) -> bool:
    """Whether an object differs from what the last loaded import read, or nobody knows that one.

    A new object is no change: what names it has changed as well."""
    return known is None or any(
        object_digest(mapping, listed[key]) != known[key] for key in listed.keys() & known.keys()
    )


def _natives(mapping: ResourceMapping) -> Iterator[str]:
    yield from (item.native for item in mapping.mappings)
    yield from mapping.semantic
    if mapping.subject is not None:
        yield from mapping.subject.natives
    if mapping.resource == MANUFACTURER_PART:
        # It decides which KN object the internal part stands for.
        yield PART


def _text(value: object) -> object:
    if isinstance(value, list):
        return [_text(item) for item in value]
    if isinstance(value, Decimal):
        return _decimal(value)
    return value if value is None or isinstance(value, str | bool | int) else str(value)


def _decimal(value: Decimal) -> str:
    try:
        return decimal_text(value)
    except ValueError:
        # Too long to write out. Import ignores it as a value; its exact parts still mark a change.
        sign, digits, exponent = value.as_tuple()
        if not isinstance(exponent, int):
            raise
        coefficient = "".join(map(str, digits)).rstrip("0")
        return f"{'-' if sign else ''}{coefficient}E{exponent + len(digits) - len(coefficient)}"
