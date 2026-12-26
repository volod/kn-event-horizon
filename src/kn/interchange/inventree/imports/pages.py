"""Read the JSON that InvenTree answers with, keeping every number exact."""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from kn.interchange.inventree.mapping import KEY
from kn.interchange.inventree.session import InstanceError
from kn.review.model import utc

type Native = Mapping[str, Any]
RESULTS = "results"


@dataclass(frozen=True, slots=True)
class ListPage:
    """One page of a list endpoint. `count` is the number of objects in the whole list."""

    count: int
    items: tuple[Native, ...]
    last: bool


def _refuse_constant(_value: str) -> Any:
    raise ValueError("not a JSON number")


def document(body: bytes) -> Any:
    """Parsed JSON with decimals instead of floats."""
    try:
        return json.loads(body, parse_float=Decimal, parse_constant=_refuse_constant)
    except (ValueError, RecursionError) as error:
        raise InstanceError("payload_invalid", "the instance did not answer with JSON") from error


def parse(body: bytes) -> ListPage:
    """A page of results, each with an integer key."""
    page = document(body)
    if not isinstance(page, dict) or type(page.get("count")) is not int:
        raise _unexpected()
    items = page.get(RESULTS)
    if not isinstance(items, list):
        raise _unexpected()
    return ListPage(page["count"], tuple(_item(item) for item in items), page.get("next") is None)


def one(body: bytes) -> Native:
    """One object of a retrieve endpoint."""
    return _item(document(body))


def item_key(item: Native) -> str:
    """The primary key as the text that bindings and source records use."""
    return str(item[KEY])


def updated_at(value: object) -> datetime | None:
    """An `updated` field. InvenTree states it in UTC, to the minute and without an offset."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip())
        return utc(parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed)
    except ValueError:
        return None


def _item(value: Any) -> Native:
    if not isinstance(value, dict) or type(value.get(KEY)) is not int:
        raise _unexpected()
    return value


def _unexpected() -> InstanceError:
    return InstanceError("payload_invalid", "the instance did not answer with its list format")
