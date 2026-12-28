"""Versioned, immutable wire contracts; imported text never supplies trusted authority."""

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal, Self, get_args

from kn_ontology.keys import version_digest
from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    StringConstraints,
    field_validator,
    model_validator,
)

from kn.contracts.model import LogicalType, decimal_text
from kn.contracts.sqlalchemy import INTEGER_MAX, INTEGER_MIN
from kn.evidence.vocabulary import FACT_REVIEW_KINDS, ReviewKind
from kn.instants import utc
from kn.keys.registry import Digest, fits_key
from kn.keys.typed import CANDIDATE_FORM, KN_ID_FORM, FactKey, QueueItemKey

Text = Annotated[StrictStr, StringConstraints(min_length=1, pattern=r"\S")]
Purpose = Literal["factual", "publication", "terminology", "integrity", "workflow"]
Outcome = Literal["accept", "reject", "revoke", "supersede"]


Instant = Annotated[datetime, BeforeValidator(utc)]


class Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class KeyPart(Frozen):
    field_id: Text
    kind: LogicalType
    value: StrictStr | StrictInt | StrictBool

    @model_validator(mode="after")
    def typed_value(self) -> Self:
        expected = {"integer": int, "boolean": bool}.get(self.kind, str)
        if type(self.value) is not expected:
            raise ValueError("key value must match its declared logical type")
        if self.kind == "integer" and not INTEGER_MIN <= int(self.value) <= INTEGER_MAX:
            raise ValueError("integer key outside BIGINT range")
        if isinstance(self.value, str):
            object.__setattr__(self, "value", self._string_value(self.value))
        return self

    def _string_value(self, value: str) -> str:
        if self.kind == "timestamp":
            return utc(value).isoformat()
        if self.kind == "date":
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                raise ValueError("use a complete ISO date key")
            return date.fromisoformat(value).isoformat()
        if self.kind == "number":
            try:
                number = Decimal(value)
            except InvalidOperation:
                raise ValueError("use an exact decimal key") from None
            if not number.is_finite() or abs(number.adjusted()) > 38:
                raise ValueError("use a finite bounded decimal key")
            return decimal_text(number)
        return value

    def native(self) -> str | int | bool | date | datetime | Decimal:
        if self.kind == "timestamp":
            return utc(self.value)
        if self.kind == "date":
            return date.fromisoformat(str(self.value))
        if self.kind == "number":
            return Decimal(str(self.value))
        return self.value


class Target(Frozen):
    contract_id: Text
    dataset: Text
    key: tuple[KeyPart, ...] = Field(min_length=1)
    scope: Literal["record", "field"]
    field_id: Text | None = None
    version: Digest
    purpose: Purpose

    @model_validator(mode="after")
    def complete_scope(self) -> Self:
        if (self.scope == "field") != (self.field_id is not None):
            raise ValueError("only a field target names a stable field ID")
        if len({part.field_id for part in self.key}) != len(self.key):
            raise ValueError("key fields must be unique")
        object.__setattr__(self, "key", tuple(sorted(self.key, key=lambda part: part.field_id)))
        return self

    @property
    def target_id(self) -> str:
        return digest(self.model_dump(mode="json"))


QUEUE_KINDS = frozenset(get_args(ReviewKind.__value__))


_IDENTITY_KINDS = "identity_"


class ItemRecord(Frozen):
    """What a fact review item states besides its candidates.

    A decision keeps it, so a rebuild can restore an item that the current claims no longer open.
    """

    kn_id: Annotated[StrictStr, KN_ID_FORM]
    field_id: Text
    fact_key: FactKey
    reason_code: Text
    opened_by: Text
    opened_at: Instant


class Choice(Frozen):
    item_id: QueueItemKey
    kind: Text
    candidates: tuple[Text, ...] = Field(min_length=1)
    selected: Text | None = None
    record: ItemRecord | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def registered(self) -> Self:
        if self.kind not in QUEUE_KINDS or len(set(self.candidates)) != len(self.candidates):
            raise ValueError("unknown review kind or duplicate candidates")
        if (self.kind in FACT_REVIEW_KINDS) != (self.record is not None):
            raise ValueError("a fact choice, and only it, keeps the content of its review item")
        if not self.kind.startswith(_IDENTITY_KINDS):
            # An identity item offers KN IDs or its own event; every other candidate is a key.
            for candidate in self.candidates:
                CANDIDATE_FORM.check(candidate)
        if self.selected is not None and self.selected not in self.candidates:
            raise ValueError("selection must name a reviewed candidate")
        object.__setattr__(self, "candidates", tuple(sorted(self.candidates)))
        return self


def _request_id(value: str) -> str:
    if not fits_key(value):
        raise ValueError("the request ID is too long for a request key")
    return value


class Request(Frozen):
    queue: Choice | None = Field(default=None, exclude_if=lambda value: value is None)
    request_id: Annotated[Text, AfterValidator(_request_id)]
    target: Target
    outcome: Outcome
    performed_at: Instant
    reason: Text
    evidence: Text
    predecessors: tuple[Digest, ...] = ()
    # The opposite decision about the same claim in another item that the reviewer reverses.
    override: Digest | None = Field(default=None, exclude_if=lambda value: value is None)

    @field_validator("predecessors")
    @classmethod
    def unique_predecessors(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(value) != len(set(value)):
            raise ValueError("predecessor decisions must be unique")
        return tuple(sorted(value))

    @model_validator(mode="after")
    def causal_outcome(self) -> Self:
        if self.outcome in {"revoke", "supersede"} and not self.predecessors:
            raise ValueError("revocation and supersession require predecessor decisions")
        if len(self.predecessors) > 1 and self.outcome != "supersede":
            raise ValueError(
                "resolving multiple branches requires an explicit superseding decision"
            )
        return self


class Decision(Request):
    schema_version: Literal[1]
    decision_id: Digest
    reviewer: Text
    recorded_at: Instant

    @model_validator(mode="after")
    def valid_event(self) -> Self:
        if self.performed_at > self.recorded_at:
            raise ValueError("human performed time cannot be in the future of recorded time")
        if self.decision_id != digest(self.model_dump(mode="json", exclude={"decision_id"})):
            raise ValueError("decision ID does not match canonical event content")
        return self


class Stamp(Frozen):
    human_verified_at: Instant | None = None
    human_verified_by: Text | None = None
    human_verification_decision_id: Digest | None = None

    @model_validator(mode="after")
    def all_or_none(self) -> Self:
        values = tuple(self.model_dump().values())
        if any(value is not None for value in values) and any(value is None for value in values):
            raise ValueError("human verification metadata must be all null or all present")
        return self


class Projection(Frozen):
    state: Literal["unreviewed", "accepted", "rejected", "revoked", "conflict"]
    stamp: Stamp = Field(default_factory=Stamp)
    heads: tuple[Digest, ...] = ()


def digest(value: object) -> str:
    return version_digest(value)
