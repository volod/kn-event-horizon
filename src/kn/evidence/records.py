"""Shared row conventions: deterministic keys, exact decimals and canonical JSON columns."""

from datetime import datetime
from decimal import Decimal, localcontext
from typing import Annotated, Any, ClassVar

from pydantic import AfterValidator, JsonValue, StrictStr

from kn.contracts.model import Contract, canonical
from kn.contracts.row_keys import row_key
from kn.evidence.contract import evidence_contract
from kn.evidence.vocabulary import TimePrecision
from kn.review.model import Frozen, Instant

NUMBER_SCALE = 18
NUMBER_INTEGER_DIGITS = 20
CONFIDENCE_SCALE = 4
NUL = "\x00"
# How other engines and translations cite a claim.
CLAIM_REFERENCE = "claim:"


def _storable(value: str) -> str:
    if NUL in value:
        raise ValueError("text must not contain NUL characters")
    return value


# Source text may be empty or whitespace: an original value is preserved exactly.
SourceString = Annotated[StrictStr, AfterValidator(_storable)]


def exact(value: Decimal, scale: int, integer_digits: int) -> Decimal:
    """Quantize to the column scale; refuse values PostgreSQL would round or overflow."""
    if not value.is_finite():
        raise ValueError("use a finite decimal")
    # Checked first: a quantized result past the precision below would signal, not refuse.
    if not value.is_zero() and value.adjusted() >= integer_digits:
        raise ValueError(f"use at most {integer_digits} integer digits")
    with localcontext(prec=scale + integer_digits + 2):
        result = value.quantize(Decimal(1).scaleb(-scale))
    if result != value:
        raise ValueError(f"use at most {scale} fractional digits; values are never rounded")
    return result


def json_object(value: dict[str, JsonValue]) -> str:
    """Conditions and qualifiers keep one canonical serialization; {} means none."""
    return canonical(value)


class Time(Frozen):
    """A UTC instant with its precision; a year-precise date keeps its stated precision."""

    at: Instant
    precision: TimePrecision


def time_columns(prefix: str, value: Time | None) -> dict[str, datetime | str | None]:
    column = prefix if prefix.startswith("valid") else f"{prefix}_at"
    return {
        column: value.at if value else None,
        f"{prefix}_precision": value.precision if value else None,
    }


def validity(valid_from: Time | None, valid_to: Time | None) -> None:
    """Validity intervals are half-open and nonempty."""
    if valid_from and valid_to and valid_to.at <= valid_from.at:
        raise ValueError("valid_to must be after valid_from in a half-open interval")


class Record(Frozen):
    """A row of one contract table with a key that its registered recipe derives.

    `LABEL` names the kind of the key. The recipe lists what identifies the row, so a new column
    changes no key. `FIRST_SEEN` columns record when KN first wrote the row and `MUTABLE` columns
    belong to projection writers: a repeated row may differ in them, and in nothing else.
    """

    TABLE: ClassVar[str]
    KEY: ClassVar[str]
    LABEL: ClassVar[str]
    FIRST_SEEN: ClassVar[frozenset[str]] = frozenset({"recorded_at"})
    MUTABLE: ClassVar[frozenset[str]] = frozenset()

    @classmethod
    def contract(cls) -> Contract:
        """The contract that stores the row."""
        return evidence_contract()

    def columns(self) -> dict[str, Any]:
        """Column values other than the key, in their Python types."""
        raise NotImplementedError

    def row(self) -> dict[str, Any]:
        columns = self.columns()
        return {self.KEY: self._key(columns), **columns}

    @property
    def key(self) -> str:
        return self._key(self.columns())

    def _key(self, columns: dict[str, Any]) -> str:
        return row_key(self.contract(), self.LABEL, columns)
