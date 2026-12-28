"""Shared value shapes of supply rows: codes, exact amounts, and claim-backed provenance."""

from decimal import Decimal
from typing import Annotated, Any, ClassVar, Self

from pydantic import AfterValidator, Field, StringConstraints, model_validator

from kn.contracts.model import Contract
from kn.contracts.sqlalchemy import INTEGER_MAX, PARTIAL_DATE
from kn.evidence.records import NUMBER_INTEGER_DIGITS, NUMBER_SCALE, Record, exact
from kn.evidence.vocabulary import AssertionType
from kn.keys.registry import Digest
from kn.keys.typed import EvidenceKey
from kn.partial_dates import partial_date
from kn.review.model import Frozen, Instant, Text
from kn.supply.contract import supply_contract

# ISO 3166-1 alpha-2 codes; `EU` names the Union where a regulation applies to it as a whole.
Country = Annotated[str, StringConstraints(strict=True, pattern=r"^[A-Z]{2}$")]
Currency = Annotated[str, StringConstraints(strict=True, pattern=r"^[A-Z]{3}$")]
Language = Annotated[
    str, StringConstraints(strict=True, pattern=r"^[a-z]{2,3}(-[A-Za-z0-9]{1,8})*$")
]
PartialDate = Annotated[
    str, StringConstraints(strict=True, pattern=PARTIAL_DATE), AfterValidator(partial_date)
]
# Counts are stored as BIGINT, so a larger value is refused before it can fail a write.
Count = Annotated[int, Field(ge=0, le=INTEGER_MAX, strict=True)]
PositiveCount = Annotated[int, Field(ge=1, le=INTEGER_MAX, strict=True)]


def _amount(value: Decimal) -> Decimal:
    return exact(value, NUMBER_SCALE, NUMBER_INTEGER_DIGITS)


# An exact decimal that PostgreSQL stores unchanged; never a float.
Amount = Annotated[Decimal, Field(strict=True), AfterValidator(_amount)]
NonNegativeAmount = Annotated[Decimal, Field(strict=True, ge=0), AfterValidator(_amount)]


class Provenance(Frozen):
    """Who stated a row and when: the source, its record version, evidence and times."""

    source_id: Text
    source_version_id: Digest
    evidence_id: EvidenceKey
    assertion_type: AssertionType
    observed_at: Instant
    recorded_at: Instant


class Observed(Provenance, Record):
    """A claim-backed supply row: its key covers its content and the stating source version.

    The source, its record version and the evidence row give rule-4 origin through a non-null
    evidence reference. A rerun of the same record version yields the same key, because the
    first-seen `recorded_at` is outside it.
    """

    @classmethod
    def contract(cls) -> Contract:
        return supply_contract()

    def content(self) -> dict[str, Any]:
        """Row-specific columns other than the key and provenance."""
        raise NotImplementedError

    def columns(self) -> dict[str, Any]:
        return {**self.content(), **self.model_dump(include=set(Provenance.model_fields))}


class Declared(Observed):
    """A row that only a cited statement may give; `DECLARED` lists its admitted assertion types.

    `derived` is never admitted, so KN cannot infer such a row from other facts.
    """

    DECLARED: ClassVar[frozenset[str]] = frozenset({"declared"})

    @model_validator(mode="after")
    def _cited(self) -> Self:
        if self.assertion_type not in self.DECLARED:
            raise ValueError(f"{self.TABLE} rows are cited declarations and are never inferred")
        return self
