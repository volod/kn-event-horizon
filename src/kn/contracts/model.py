"""Small immutable model shared by validators, engines, and import adapters."""

import json
from dataclasses import dataclass
from decimal import (
    MAX_EMAX,
    MIN_EMIN,
    ROUND_CEILING,
    Context,
    Decimal,
    Inexact,
    InvalidOperation,
)
from typing import Annotated, Literal

from pydantic import PlainSerializer

LogicalType = Literal["string", "integer", "number", "boolean", "date", "timestamp"]
LOGICAL_TYPES: tuple[LogicalType, ...] = (
    "string",
    "integer",
    "number",
    "boolean",
    "date",
    "timestamp",
)
# The most digits an identifying decimal writes. `NUMERIC(38,18)` needs 38 and a typed review key
# at most 77, so the bound refuses only hostile input such as `1e999999999`, before writing it out.
DECIMAL_TEXT_DIGITS = 1000


def canonical(value: object) -> str:
    """Sorted, compact ASCII JSON: the serialization behind every digest and stored document."""
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def decimal_text(value: Decimal) -> str:
    """The one exact text of an identifying decimal, `-?(0|[1-9][0-9]*)(\\.[0-9]*[1-9])?`.

    It reads the digits and never uses a decimal context, so it never rounds. Equal values give
    one text: no exponent, no padded zeros, and `0` for every zero. Non-finite values and values
    that would write more than `DECIMAL_TEXT_DIGITS` digits are refused with `ValueError`.
    """
    sign, digits, exponent = value.as_tuple()
    if not isinstance(exponent, int):
        raise ValueError("use a finite decimal")
    # A coefficient has no leading zeros; zero is the single digit 0.
    significant = "".join(map(str, digits)).rstrip("0")
    if not significant:
        return "0"
    point = len(digits) + exponent
    if max(1, point) + max(0, len(significant) - point) > DECIMAL_TEXT_DIGITS:
        raise ValueError(f"use a decimal of at most {DECIMAL_TEXT_DIGITS} digits")
    whole = significant[: max(0, point)].ljust(max(1, point), "0")
    fraction = "0" * max(0, -point) + significant[max(0, point) :]
    return ("-" if sign else "") + whole + ("." + fraction if fraction else "")


def within_tolerance(first: Decimal, second: Decimal, tolerance: Decimal) -> bool:
    """Whether `|first - second| <= tolerance` exactly, at any ambient decimal context.

    Each difference rounds toward +infinity in a context that holds the tolerance exactly, so a
    rounded difference exceeds the tolerance only when the exact one does, and hostile exponents
    cost no more than the tolerance's digits. A tolerance that no context holds exactly, non-finite
    or below `1E-999999999999999999`, is refused with `ValueError`.
    """
    refusal = "use a finite tolerance in the decimal exponent range"
    if not tolerance.is_finite():
        raise ValueError(refusal)
    digits = len(tolerance.as_tuple().digits)
    held = Context(prec=digits, Emax=MAX_EMAX, Emin=MIN_EMIN, traps=[InvalidOperation, Inexact])
    try:
        held.create_decimal(tolerance)
    except Inexact as error:
        raise ValueError(refusal) from error
    upward = Context(
        prec=digits, rounding=ROUND_CEILING, Emax=MAX_EMAX, Emin=MIN_EMIN, traps=[InvalidOperation]
    )
    return (
        upward.subtract(first, second) <= tolerance and upward.subtract(second, first) <= tolerance
    )


# A decimal field whose JSON form, and so every digest of a JSON dump, is the one exact text.
ExactDecimal = Annotated[Decimal, PlainSerializer(decimal_text, return_type=str, when_used="json")]


@dataclass(frozen=True)
class Reference:
    table: str
    fields: tuple[str, ...]
    target_fields: tuple[str, ...]


@dataclass(frozen=True)
class Field:
    name: str
    field_id: str
    logical_type: LogicalType
    required: bool
    primary_key: bool
    description: str = ""
    reference: Reference | None = None
    enum: tuple[str, ...] = ()
    partial_date: bool = False
    precision: int = 38
    scale: int = 18
    extensions_json: str = "{}"
    physical_type: str = ""


@dataclass(frozen=True)
class Table:
    name: str
    fields: tuple[Field, ...]
    csv: bool
    description: str = ""
    extensions_json: str = "{}"

    @property
    def primary_key(self) -> tuple[str, ...]:
        return tuple(field.name for field in self.fields if field.primary_key)


@dataclass(frozen=True)
class Contract:
    contract_id: str
    version: str
    digest: str
    schema: str
    source_profile: str
    tables: tuple[Table, ...]
    document_json: str = "{}"
    references_json: str = "{}"

    def table(self, name: str) -> Table:
        return next(table for table in self.tables if table.name == name)
