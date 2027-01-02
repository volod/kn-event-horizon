"""Map one interchange field, or its value in wire form, onto a claim statement and back."""

import json
from datetime import datetime
from decimal import Decimal
from typing import Any, cast

from kn.contracts.model import canonical, decimal_text
from kn.evidence.records import Time
from kn.evidence.values import (
    BooleanValue,
    ConceptValue,
    DateValue,
    Missing,
    NumberValue,
    ObjectValue,
    TextValue,
)
from kn.evidence.vocabulary import MissingReason
from kn.identity.tracking.delivery import Statement
from kn.instants import read, utc
from kn.interchange.claim_reference import locator
from kn.interchange.errors import InterchangeError, problem
from kn.interchange.model import FieldSpec

type FieldValue = TextValue | NumberValue | BooleanValue | DateValue | ObjectValue | ConceptValue
type ClaimValue = FieldValue | Missing | None


def field_statement(field: dict[str, Any], spec: FieldSpec) -> Statement | None:
    """One stated field. A field the package leaves unstated is omitted, not cleared."""
    if field.get("change") == "not_stated":
        return None
    provenance = field["provenance"]
    try:
        return Statement(
            field_id=spec.field_id,
            value=_value(field, spec),
            locator=locator(provenance),
            conditions=_conditions(field),
            valid_from=_end(field, "valid_from"),
            valid_to=_end(field, "valid_to"),
        )
    except ValueError:
        raise InterchangeError(
            [problem(("fields",), "value", "use a storable field value")]
        ) from None


def fetched_at(value: str) -> datetime:
    """A UTC timestamp from a package provenance or manifest."""
    parsed = read(value)
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise InterchangeError([problem(("fetched_at",), "provenance", "use a UTC timestamp")])
    return parsed


def _end(field: dict[str, Any], name: str) -> Time | None:
    """One end of the validity interval, or None for an open end.

    The precision follows the instant, so two texts of one instant state one time.
    """
    value = (field.get("validity") or {}).get(name)
    if value is None:
        return None
    at = utc(value)
    return Time(at=at, precision="subsecond" if at.microsecond else "second")


def _conditions(field: dict[str, Any]) -> dict[str, Any]:
    raw = field.get("conditions")
    return raw if isinstance(raw, dict) else {}


def _value(field: dict[str, Any], spec: FieldSpec) -> ClaimValue:
    if field.get("change") == "emptied":
        return None
    reason = field.get("missing_reason")
    if isinstance(reason, str):
        return Missing(reason=cast(MissingReason, reason))
    return typed_value(field.get("value"), spec)


def typed_value(raw: object, spec: FieldSpec) -> FieldValue:
    """The claim value of a value in wire form. ValueError when it does not fit the field."""
    if spec.value_kind == "boolean":
        if not isinstance(raw, bool):
            raise ValueError("boolean")
        return BooleanValue(boolean=raw)
    if spec.value_kind in {"integer", "decimal"}:
        return _number(raw, spec)
    if spec.value_kind == "date":
        if not isinstance(raw, str):
            raise ValueError("date")
        return DateValue(date=raw)
    if spec.value_kind == "kn_id":
        if not isinstance(raw, str):
            raise ValueError("kn_id")
        return ObjectValue(kn_id=raw)
    if spec.value_kind == "json":
        if not isinstance(raw, dict):
            raise ValueError("json")
        return TextValue(text=canonical(raw), language="und")
    if not isinstance(raw, str):
        raise ValueError("text")
    if spec.value_kind == "concept":
        return ConceptValue(concept=raw)
    return TextValue(text=raw, language="und")


def wire_form(value: object, spec: FieldSpec) -> object:
    """The wire form of a stored claim value, the reverse of `typed_value`.

    A database returns every number as a Decimal and a JSON value as its text. A value that does
    not fit the field stays as it is, so the check of the record refuses it.
    """
    if spec.value_kind == "json" and isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return value
        return parsed if isinstance(parsed, dict) else value
    if isinstance(value, bool) or not isinstance(value, int | Decimal):
        return value
    if spec.value_kind == "decimal":
        return decimal_text(Decimal(value))
    if spec.value_kind == "integer" and value == int(value):
        return int(value)
    return value


def _number(raw: object, spec: FieldSpec) -> NumberValue:
    if spec.value_kind == "integer":
        if isinstance(raw, bool) or not isinstance(raw, int):
            raise ValueError("integer")
        number = Decimal(raw)
    else:
        if not isinstance(raw, str):
            raise ValueError("decimal")
        number = Decimal(raw)
    if spec.unit is None:
        return NumberValue(number=number)
    return NumberValue(number=number, normalized_unit=spec.unit, conversion_rule="stated")
