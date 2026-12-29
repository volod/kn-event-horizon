"""What a record version leaves empty, with the evidence that a claim about it cites.

An older version can state a value for a field that a newer one stated empty. The value then gets its
claim, and the empty statement supersedes it, with a claim of its own when it had nothing to empty
before. The newer delivery is over by then, so its journal entry keeps what that claim needs.
"""

from typing import Self

from pydantic import Field, JsonValue, model_validator

from kn.evidence.records import SourceString, Time, validity
from kn.evidence.vocabulary import AssertionType, EvidenceClass, LocatorKind, RevisionKind
from kn.keys.registry import Digest
from kn.review.model import Frozen, Instant, Text


def _omitted(value: object) -> bool:
    return value is None or value == {}


class Stated(Frozen):
    """What a source states about a value, apart from the value."""

    original_value: SourceString | None = Field(default=None, exclude_if=_omitted)
    original_unit: Text | None = Field(default=None, exclude_if=_omitted)
    conditions: dict[str, JsonValue] = Field(default_factory=dict, exclude_if=_omitted)
    locator: Text
    event: Time | None = Field(default=None, exclude_if=_omitted)
    published: Time | None = Field(default=None, exclude_if=_omitted)
    valid_from: Time | None = Field(default=None, exclude_if=_omitted)
    valid_to: Time | None = Field(default=None, exclude_if=_omitted)
    revision_kind: RevisionKind | None = Field(default=None, exclude_if=_omitted)

    @model_validator(mode="after")
    def _interval(self) -> Self:
        validity(self.valid_from, self.valid_to)
        return self


class Citation(Frozen):
    origin_uri: Text
    captured_at: Instant
    curator: Text
    source_id: Text | None = None


class Blank(Stated):
    """A field that the source stated empty, or a set, which leaves every other member out."""

    field_id: Text


class Blanks(Frozen):
    """The empty statements of one version and the evidence that they share."""

    origin_uri: Text
    locator_kind: LocatorKind
    rights: Text
    contract_digest: Digest
    assertion_type: AssertionType
    evidence_class: EvidenceClass
    citation: Citation | None = Field(default=None, exclude_if=_omitted)
    fields: tuple[Blank, ...] = Field(min_length=1)
