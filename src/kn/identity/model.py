"""Typed identity payloads. Execution of matching and change detection is separate."""

import re
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, Field, model_validator

from kn.identity.issuers import canonicalize
from kn.identity.tracking.blanks import Blanks
from kn.keys.registry import Digest, derive
from kn.keys.typed import KN_ID_FORM, ArchiveId, FetchRef, SetItemKey
from kn.review.model import Frozen, Instant, Text, digest

Authority = Literal["authoritative", "source_qualified", "weak"]
Method = Literal["authoritative_key", "existing_link", "scored_match", "review_decision", "minted"]
# A `left_out` record belongs to a retired object, which takes no records.
MatchDecision = Literal["link", "review", "mint", "left_out"]
MatchRoute = Literal[
    "authoritative_key",
    "existing_link",
    "scored_match",
    "conflict",
    "no_match",
    "retired",
]
MATCH_LINK_METHODS: dict[MatchRoute, Method] = {
    "authoritative_key": "authoritative_key",
    "existing_link": "existing_link",
    "scored_match": "scored_match",
    "no_match": "minted",
}


def uuid7(value: str) -> str:
    return KN_ID_FORM.check(value)


KnId = Annotated[Text, AfterValidator(uuid7)]
# Some normalizers write identifiers in upper case.
_KN_ID = re.compile(r"kn:[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.IGNORECASE)


def without_kn_ids(text: str) -> str:
    """The text without the values of its KN IDs, for an order that no key may decide.

    A source can state a KN ID, such as the maker of an inventory's part.
    """
    return _KN_ID.sub("kn:", text)


# A character takes at most twelve bytes of the 65,536 that a canonical key input may have.
_SURELY_KEYED_CHARACTERS = 5_000


Probability = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
Score = Annotated[float, Field(allow_inf_nan=False)]


class SourceKey(Frozen):
    source: Text
    key: Text

    @model_validator(mode="after")
    def _has_record_id(self) -> Self:
        # Deriving is cheap but frequent, so only a text that could exceed the key input is tried.
        if len(self.source) + len(self.key) > _SURELY_KEYED_CHARACTERS:
            _ = self.record_id
        return self

    @property
    def record_id(self) -> str:
        return derive("srcrecord", {"source": self.source, "native_key": self.key}).text


class Mint(Frozen):
    kind: Literal["minted"] = "minted"
    kn_id: KnId
    entity_class: Text
    anchor: SourceKey


class ClassStated(Frozen):
    """A linked record states a class that its object did not have from this record."""

    kind: Literal["class_stated"] = "class_stated"
    kn_id: KnId
    entity_class: Text
    record: SourceKey


class Link(Frozen):
    kind: Literal["linked"] = "linked"
    record: SourceKey
    kn_id: KnId
    method: Method
    score: Score | None = None
    probability: Probability | None = None
    profile_digest: Digest | None = None
    profile_version: Text | None = None
    match_id: Digest | None = None

    @model_validator(mode="after")
    def scored_context(self) -> Self:
        if self.method == "scored_match" and any(
            value is None
            for value in (
                self.score,
                self.probability,
                self.profile_digest,
                self.profile_version,
                self.match_id,
            )
        ):
            raise ValueError("scored links require a stored match and versioned profile")
        return self


class Unlink(Frozen):
    kind: Literal["unlinked"] = "unlinked"
    record: SourceKey
    kn_id: KnId


class Identifier(Frozen):
    kind: Literal["identifier_recorded"] = "identifier_recorded"
    kn_id: KnId
    namespace: Text
    value: Text
    issuer: Text
    authority: Authority
    valid_from: Instant
    valid_to: Instant | None = None

    @model_validator(mode="after")
    def valid_identifier(self) -> Self:
        canonicalize(self)
        if self.valid_to is not None and self.valid_to <= self.valid_from:
            raise ValueError("identifier validity must be a nonempty half-open interval")
        return self


class Merge(Frozen):
    kind: Literal["merged"] = "merged"
    kn_id: KnId
    survivor: KnId


class Assignment(Frozen):
    item_id: Digest
    successor: KnId


class Split(Frozen):
    kind: Literal["split"] = "split"
    kn_id: KnId
    successors: tuple[KnId, ...] = Field(min_length=2)
    assignments: tuple[Assignment, ...] = ()


class Reclassify(Frozen):
    """A reviewed change of the classes. The KN ID, the links and the claims stay."""

    kind: Literal["reclassified"] = "reclassified"
    kn_id: KnId
    added: Text | None = None
    ended: Text | None = None

    @model_validator(mode="after")
    def has_effect(self) -> Self:
        if self.added is None and self.ended is None:
            raise ValueError("a reclassification adds a class, ends one, or both")
        if self.added == self.ended:
            raise ValueError("a reclassification adds and ends different classes")
        return self


class Retire(Frozen):
    kind: Literal["retired"] = "retired"
    kn_id: KnId


class Restore(Frozen):
    kind: Literal["restored"] = "restored"
    kn_id: KnId


class Attribute(Frozen):
    kind: Literal["attribute_recorded"] = "attribute_recorded"
    kn_id: KnId
    field_id: Text
    original: Text
    normalized: Text
    normalizer: Text
    profile_digest: Digest
    record: SourceKey


# Whether the value is a change that starts later. An older version that arrives late then still holds
# until that start.
Scheduled = Annotated[bool, Field(strict=True, exclude_if=lambda value: not value)]


class ItemHash(Frozen):
    item_key: SetItemKey
    digest: Digest
    scheduled: Scheduled = False


class FieldHash(Frozen):
    field_id: Text
    digest: Digest
    scheduled: Scheduled = False
    # An empty tuple represents a stated empty set; a scalar field omits this member.
    items: tuple[ItemHash, ...] | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def set_digest(self) -> Self:
        if self.items is not None:
            keys = [item.item_key for item in self.items]
            if keys != sorted(set(keys)):
                raise ValueError("set item hashes must be unique and ordered by item key")
            if self.digest != item_hash_digest(self.items):
                raise ValueError("set field digest must bind its item hashes")
        return self


def item_hash_digest(items: tuple[ItemHash, ...]) -> str:
    return digest([item.model_dump(mode="json") for item in items])


class Version(Frozen):
    kind: Literal["version_recorded"] = "version_recorded"
    record: SourceKey
    version: Text
    content_digest: Digest
    field_hashes: tuple[FieldHash, ...]
    observed_at: Instant
    source_updated_at: Instant | None = None
    fetch_id: FetchRef
    archive_record_id: ArchiveId
    code_digest: Digest
    # Only fragments using a parent's link record it.
    parent_link_id: Digest | None = Field(default=None, exclude_if=lambda value: value is None)
    # What the version leaves empty: a value that arrives late needs its evidence.
    blanks: Blanks | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def unique_fields(self) -> Self:
        stated = {item.field_id: item for item in self.field_hashes}
        if len(stated) != len(self.field_hashes):
            raise ValueError("duplicate field hashes")
        blank = [] if self.blanks is None else [item.field_id for item in self.blanks.fields]
        sets = {key for key, item in stated.items() if item.items is not None}
        if len(set(blank)) != len(blank) or not sets <= set(blank) <= stated.keys():
            raise ValueError("blanks must name each stated set and only stated fields, once")
        return self

    def stated(self, field_id: str) -> FieldHash | None:
        return next((item for item in self.field_hashes if item.field_id == field_id), None)

    def holds(self, field_id: str, item_key: str | None) -> bool:
        """Whether the version states a value for a scalar field, or a set with this member."""
        field = self.stated(field_id)
        if field is None:
            return False
        if field.items is not None:
            return any(item.item_key == item_key for item in field.items)
        blank = () if self.blanks is None else self.blanks.fields
        return item_key is None and all(item.field_id != field_id for item in blank)

    def schedules(self, field_id: str, item_key: str | None) -> bool:
        """Whether the version states a later change of a scalar field or set member."""
        field = self.stated(field_id)
        if field is None or field.items is None:
            return field is not None and item_key is None and field.scheduled
        return any(item.scheduled for item in field.items if item.item_key == item_key)


class Feature(Frozen):
    field_id: Text
    left: Text | None
    right: Text | None
    comparator: Text
    outcome: Text
    weight: Score


class Candidate(Frozen):
    kn_id: KnId
    features: tuple[Feature, ...]
    score: Score
    probability: Probability


class MatchTrace(Frozen):
    request_digest: Digest
    source_version: Text
    route: MatchRoute
    prior: Probability
    minted_id: KnId | None = None
    followup_count: int = Field(default=0, ge=0, strict=True)


class Match(Frozen):
    # A review decision carries both, so that accepting it needs no other input.
    review_observation: Text | None = Field(default=None, exclude_if=lambda value: value is None)
    review_profile: Text | None = Field(default=None, exclude_if=lambda value: value is None)
    kind: Literal["match_recorded"] = "match_recorded"
    record: SourceKey
    profile_digest: Digest
    profile_version: Text
    candidates: tuple[Candidate, ...]
    decision: MatchDecision
    selected: KnId | None = None
    trace: MatchTrace


# An `outdated` field of a late version has no effect, because a newer version states another value.
Change = Literal["added", "changed", "unchanged", "emptied", "not_stated", "removed", "outdated"]


class FieldChange(Frozen):
    """One field of a record version against the record's previous statement of that field."""

    field_id: Text
    change: Change
    previous_hash: Digest | None = None
    current_hash: Digest | None = None
    item_key: SetItemKey | None = Field(default=None, exclude_if=lambda value: value is None)
    # The newer version that leaves the field or set member empty, so it supersedes a late value.
    emptied_by: Digest | None = Field(default=None, exclude_if=lambda value: value is None)
    # The version whose claim this change repeats or comes before, when that is not the latest one.
    compared_with: Digest | None = Field(default=None, exclude_if=lambda value: value is None)

    @property
    def slot(self) -> tuple[str, str | None]:
        return self.field_id, self.item_key

    @model_validator(mode="after")
    def hashes(self) -> Self:
        previous, current = self.previous_hash is not None, self.current_hash is not None
        expected = {
            "added": not previous and current,
            "changed": previous and current and self.previous_hash != self.current_hash,
            "emptied": previous and current and self.previous_hash != self.current_hash,
            "unchanged": current and self.previous_hash == self.current_hash,
            "not_stated": not current,
            "removed": previous and not current,
            "outdated": not previous and current,
        }
        if not expected[self.change]:
            raise ValueError(f"field change {self.change} has inconsistent hashes")
        if self.emptied_by is not None and self.change not in {"added", "changed"}:
            raise ValueError("a newer version can empty only a value that is added or changed")
        if self.compared_with is not None and self.change in {"not_stated", "outdated"}:
            raise ValueError("only a claim or a confirmation is compared with a newer version")
        return self


class ChangeSet(Frozen):
    kind: Literal["changes_recorded"] = "changes_recorded"
    version_id: Digest
    changes: tuple[FieldChange, ...]


class Seen(Frozen):
    """A later fetch of an already recorded version with identical content."""

    kind: Literal["record_seen"] = "record_seen"
    version_id: Digest
    fetch_id: FetchRef
    archive_record_id: ArchiveId
    observed_at: Instant


Payload = Annotated[
    Mint
    | ClassStated
    | Link
    | Unlink
    | Merge
    | Split
    | Reclassify
    | Retire
    | Restore
    | Identifier
    | Attribute
    | Version
    | Match
    | ChangeSet
    | Seen,
    Field(discriminator="kind"),
]
