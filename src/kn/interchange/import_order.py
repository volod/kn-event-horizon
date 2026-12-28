"""The order of statements inside one package, and the ties that it cannot order.

Observations of one subject and condition set are fetches of one record, so a package may hold
several. Their fetch times order them. At one fetch time a value stands before a missing reason, and
that before an empty statement. Different values of one time, or different missing reasons without a
value, have no order: the package is refused. One value with two validity intervals is two values.
"""

from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime
from typing import Any

from kn.contracts.model import canonical
from kn.evidence.records import Time
from kn.evidence.values import Missing, Value
from kn.identity.tracking.delivery import Delivery, Statement
from kn.interchange.errors import InterchangeError, problem
from kn.interchange.import_identity import record_source
from kn.interchange.import_values import fetched_at, field_statement
from kn.interchange.model import FieldSpec, InterchangeContract

_EMPTIED, _MISSING, _VALUE = range(3)


def refuse_ties(records: Iterable[dict[str, Any]], contract: InterchangeContract) -> None:
    """Refuse a field of one record whose strongest statements of one fetch time disagree."""
    stated: dict[tuple[str, str, datetime], list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        if "lifecycle" in record:
            continue  # An object is listed once, and states each field once.
        source = record_source("", record).key
        for field in record["fields"]:
            if field["change"] != "not_stated":
                at = fetched_at(str(field["provenance"]["fetched_at"]))
                stated[source, str(field["field_id"]), at].append(field)
    for (_, field_id, _), fields in stated.items():
        if len(fields) > 1 and _disagree(fields, contract.fields_by_id[field_id]):
            hint = "state one value or missing reason of a field at one fetch time"
            raise InterchangeError([problem(("fields",), "conflict", hint)])


def load_order(delivery: Delivery) -> tuple[datetime, int, str]:
    """Deliveries by fetch time, and of one time the strongest statement last, so it is current.

    Producer keys, digests and fetch IDs take no part. Deliveries that are equal here state the same.
    """
    (statement,) = delivery.statements
    content = [
        statement.field_id,
        statement.conditions,
        None if statement.value is None else statement.value.model_dump(mode="json"),
        [None if end is None else end.model_dump(mode="json") for end in _interval(statement)],
        delivery.origin_uri,
        delivery.rights,
    ]
    return delivery.fetched_at, _strength(statement.value), canonical(content)


def _interval(statement: Statement) -> tuple[Time | None, Time | None]:
    return statement.valid_from, statement.valid_to


def _strength(value: Value | None) -> int:
    if value is None:
        return _EMPTIED
    return _MISSING if isinstance(value, Missing) else _VALUE


def _disagree(fields: list[dict[str, Any]], spec: FieldSpec) -> bool:
    statements = [item for field in fields if (item := field_statement(field, spec)) is not None]
    strongest = max(_strength(item.value) for item in statements)
    held = [
        (item.value, item.conditions, _interval(item))
        for item in statements
        if _strength(item.value) == strongest and strongest != _EMPTIED
    ]
    return any(item != held[0] for item in held)
