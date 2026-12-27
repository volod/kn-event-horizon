"""Map one interchange field onto a claim statement."""

from datetime import datetime
from decimal import Decimal
from typing import Any, cast

from kn.contracts.model import canonical
from kn.evidence.records import Time
from kn.evidence.values import BooleanValue, DateValue, Missing, NumberValue, ObjectValue, TextValue
from kn.evidence.vocabulary import MissingReason
from kn.identity.tracking.delivery import Statement
from kn.instants import utc
from kn.interchange.claim_reference import locator, reference
from kn.interchange.errors import InterchangeError, problem
from kn.interchange.import_model import OWNER_PRIVATE
from kn.interchange.model import FieldSpec
from kn.review.model import digest

type ClaimValue = TextValue | NumberValue | BooleanValue | DateValue | ObjectValue | Missing | None


def applied_rights(same_producer: bool, licence: str) -> str:
    """Other producers stay owner_private until a person reviews the licence."""
    return licence if same_producer else OWNER_PRIVATE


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


def field_version(statement: Statement, provenance: dict[str, Any]) -> str:
    """A stable version of this field. The same package repeats; a new value is a new version.

    Conditions count only without a value. An earlier package could not state them there, so its
    versions keep their text, and the same claim stated with conditions is a version of its own.
    A validity interval counts when the field has one, for the same reason.
    """
    value = None if statement.value is None else statement.value.model_dump(mode="json")
    content: dict[str, Any] = {
        "claim": reference(provenance),
        "field": statement.field_id,
        "value": value,
    }
    if statement.conditions and (value is None or isinstance(statement.value, Missing)):
        content["conditions"] = statement.conditions
    if statement.valid_from is not None or statement.valid_to is not None:
        content["validity"] = [
            None if end is None else end.model_dump(mode="json")
            for end in (statement.valid_from, statement.valid_to)
        ]
    return digest(content)


def fetched_at(value: str) -> datetime:
    """A UTC timestamp from a package provenance or manifest."""
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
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


def typed_value(
    raw: object, spec: FieldSpec
) -> TextValue | NumberValue | BooleanValue | DateValue | ObjectValue:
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
    return TextValue(text=raw, language="und")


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
