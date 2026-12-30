"""Record keys, versions and stated fields read through a reviewed crawler mapping."""

import re
from collections.abc import Mapping
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from kn.contracts.model import canonical
from kn.evidence.records import Time
from kn.evidence.vocabulary import TimePrecision
from kn.identity.model import SourceKey
from kn.identity.tracking.delivery import Ordering
from kn.instants import read

type Native = Mapping[str, Any]
UPDATED = "updated_at"
_PARTIAL: dict[int, tuple[str, TimePrecision]] = {4: ("%Y", "year"), 7: ("%Y-%m", "month")}
_ISO_TIME = re.compile(r"T(\d{2})(:\d{2})?(:\d{2})?(\.\d+)?")
# The finest strptime directive in a declared format gives the stated precision.
_DIRECTIVES: tuple[tuple[str, TimePrecision], ...] = (
    ("%f", "subsecond"),
    ("%S", "second"),
    ("%M", "minute"),
    ("%H", "hour"),
    ("%I", "hour"),
    ("%d", "day"),
    ("%j", "day"),
    ("%m", "month"),
    ("%b", "month"),
    ("%B", "month"),
)


def ordering(mapping: Native) -> Ordering:
    """A version field orders versions, unless it is the record's updated time."""
    updated = {item["native"] for item in mapping.get("time_fields", ()) if _updated(item)}
    version = mapping.get("version_field")
    if version is not None and version not in updated:
        return "version"
    return "updated" if updated else "fetch"


def record_key(mapping: Native, source_id: str, native: Native) -> SourceKey:
    """One key field keeps its exact text; several form a canonical JSON array."""
    parts = [_text(native.get(name)) for name in mapping["record_key"]]
    if any(part is None for part in parts):
        raise ValueError("record_key_missing")
    key = parts[0] if len(parts) == 1 else canonical(parts)
    assert key is not None
    return SourceKey(source=source_id, key=key)


def version(mapping: Native, native: Native) -> str | None:
    name = mapping.get("version_field")
    return None if name is None else _text(native.get(name))


def updated_at(mapping: Native, native: Native) -> datetime | None:
    """The source updated time; a naive value needs the mapping's declared time zone."""
    for item in mapping.get("time_fields", ()):
        if _updated(item) and (value := _text(native.get(item["native"]))) is not None:
            return stated_time(item, value).at
    return None


def stated_time(item: Native, value: str) -> Time:
    """A time field's value with the precision it states.

    Without a declared `format`, ISO 8601 text is read, including a bare year or year-month.
    A value without an offset needs the field's declared time zone. Errors are `time_invalid`.
    """
    try:
        if "format" in item:
            parsed = _as_written(value, item["format"])
            precision: TimePrecision = next(
                (level for code, level in _DIRECTIVES if code in item["format"]), "year"
            )
        elif len(value) in _PARTIAL:
            pattern, precision = _PARTIAL[len(value)]
            parsed = _as_written(value, pattern)
        else:
            parsed = read(value)
            precision = _iso_precision(value)
        if parsed.tzinfo is None:
            if "timezone" not in item:
                raise ValueError("naive time")
            parsed = parsed.replace(tzinfo=ZoneInfo(item["timezone"]))
        return Time(at=parsed, precision=precision)
    except (ValueError, OverflowError, ZoneInfoNotFoundError):
        raise ValueError("time_invalid") from None


def _as_written(value: str, pattern: str) -> datetime:
    """Parse the text; the caller applies the declared time zone when it states no offset."""
    return datetime.strptime(value, pattern)  # noqa: DTZ007


def _iso_precision(value: str) -> TimePrecision:
    match = _ISO_TIME.search(value.replace(" ", "T", 1))
    if match is None:
        return "day"
    _, minute, second, fraction = match.groups()
    if fraction:
        return "subsecond"
    return "second" if second else "minute" if minute else "hour"


def stated(mapping: Native, native: Native) -> dict[str, Any]:
    """Mapped fields the record states, by field ID. An omitted field is not stated.

    None marks a field stated empty: null, a blank string, or an empty list or object.
    """
    result: dict[str, Any] = {}
    for item in mapping["fields"]:
        if item["native"] in native:
            value = native[item["native"]]
            result[item["field_id"]] = None if is_empty(value) else value
    return result


def _updated(item: Native) -> bool:
    return item.get("semantics") == UPDATED


def is_empty(value: object) -> bool:
    if isinstance(value, str):
        return not value.strip()
    return value is None or (isinstance(value, list | dict) and not value)


def _text(value: object) -> str | None:
    if isinstance(value, bool) or is_empty(value):
        return None
    if isinstance(value, int | str):
        return str(value)
    raise ValueError("record keys and versions are text or integers")
