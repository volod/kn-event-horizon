"""One mapped delivery of a source record: the fields it states and where it came from."""

import json
import re
from collections.abc import Iterator
from datetime import datetime
from typing import Literal, Self

from pydantic import Field, model_validator

from kn.evidence.model import Evidence
from kn.evidence.values import Missing, TextValue, Value
from kn.evidence.vocabulary import AssertionType, EvidenceClass, LocatorKind
from kn.identity.model import FieldHash, ItemHash, SourceKey, Version, item_hash_digest
from kn.identity.tracking.blanks import Blank, Blanks, Citation, Stated
from kn.keys.registry import Digest, derive, fits_key
from kn.keys.typed import ArchiveId, FetchRef
from kn.review.model import Frozen, Instant, Text, digest

# Versions of one record order by this basis, then by fetch time, then by journal position. Except
# under `fetch`, the version text that the source stated comes before the journal position.
type Ordering = Literal["version", "updated", "fetch"]
_NUMERIC = re.compile(r"[0-9]+")
_TIMES = {"event", "published", "valid_from", "valid_to"}


class Reading(Stated):
    """Mapped evidence for a scalar field or one set member."""

    value: Value | None = None

    @model_validator(mode="after")
    def _tracker_owns_empty(self) -> Self:
        if isinstance(self.value, Missing) and self.value.reason == "source_empty":
            raise ValueError("state an empty field with a null value; tracking records it")
        if isinstance(self.value, TextValue) and not self.value.text.strip():
            raise ValueError("state blank text as an empty field with a null value")
        return self

    @property
    def scheduled(self) -> bool:
        return self.revision_kind == "scheduled"

    @property
    def digest(self) -> str:
        """The field hash: an empty statement hashes alike whatever its original text."""
        times = self.model_dump(mode="json", include=_TIMES, exclude_none=True)
        context = {"conditions": self.conditions, "unit": self.original_unit, **times}
        if self.scheduled:
            context["revision_kind"] = self.revision_kind
        if self.value is None:
            return digest({**context, "empty": True})
        value = self.value.model_dump(mode="json")
        return digest({**context, "value": value, "original": self.original_value})


class Statement(Reading):
    """One stated scalar field; a null value means the source stated it empty."""

    field_id: Text


class SetItem(Reading):
    value: Value = Field()

    @model_validator(mode="after")
    def _has_value(self) -> Self:
        if isinstance(self.value, Missing):
            raise ValueError("a set item must state a value")
        return self

    @property
    def item_key(self) -> str:
        # A conversion rule describes how the value was obtained, not the value itself.
        value = self.value.model_dump(mode="json", exclude={"conversion_rule"})
        conditions = digest(self.conditions)
        fields = {"value_sha256": digest(value), "conditions_sha256": conditions}
        return derive("setitem", fields).text


class SetStatement(Frozen):
    """The complete membership stated for one accumulate field in this delivery."""

    field_id: Text
    locator: Text
    items: tuple[SetItem, ...]

    @model_validator(mode="after")
    def _unique_items(self) -> Self:
        if len({item.item_key for item in self.items}) != len(self.items):
            raise ValueError("a set states each item once")
        return self

    def field_hash(self) -> FieldHash:
        hashes = (ItemHash(item_key=item.item_key, digest=item.digest) for item in self.items)
        items = tuple(sorted(hashes, key=lambda item: item.item_key))
        return FieldHash(field_id=self.field_id, digest=item_hash_digest(items), items=items)


def _claim_texts(reading: Reading) -> Iterator[str]:
    """The texts that a claim key holds as text. The value text enters as a digest."""
    if reading.original_unit is not None:
        yield reading.original_unit
    if reading.value is not None:
        for name, column in reading.value.columns().items():
            if isinstance(column, str) and name != "value_text":
                yield column


class Delivery(Frozen):
    """A record as one fetch delivered it. Fields it omits are not stated."""

    record: SourceKey
    # A fragment with only a weak key resolves through its parent record's link.
    parent: SourceKey | None = None
    version: Text | None = None
    source_updated_at: Instant | None = None
    ordering: Ordering
    fetch_id: FetchRef
    archive_record_id: ArchiveId
    fetched_at: Instant
    origin_uri: Text
    locator_kind: LocatorKind
    rights: Text
    code_digest: Digest
    contract_digest: Digest
    assertion_type: AssertionType
    evidence_class: EvidenceClass
    citation: Citation | None = None
    statements: tuple[Statement, ...] = ()
    sets: tuple[SetStatement, ...] = ()

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        fields: tuple[Statement | SetStatement, ...] = (*self.statements, *self.sets)
        if len({item.field_id for item in fields}) != len(fields):
            raise ValueError("a delivery states each field once")
        if self.parent is not None and (
            self.parent == self.record or self.parent.source != self.record.source
        ):
            raise ValueError("a parent record is another record of the same source")
        if self.ordering == "version" and not (
            self.version is not None and _NUMERIC.fullmatch(self.version)
        ):
            raise ValueError("ordering by source version requires a numeric version")
        if self.ordering == "fetch" and self.version is not None:
            # Each fetch has a place of its own there, and a stated version keeps the one it has.
            raise ValueError("ordering by fetch time takes no source version")
        if self.ordering == "updated" and self.source_updated_at is None:
            raise ValueError("ordering by updated time requires the source updated time")
        # Refuse unusable provenance before anything reaches the durable journal.
        self._check_keys()
        return self

    def _check_keys(self) -> None:
        """Refuse a delivery whose evidence or claims would have no key."""
        readings: list[Reading] = [
            *self.statements,
            *(item for group in self.sets for item in group.items),
        ]
        locators = {"/", *(item.locator for item in readings)}
        locators.update(group.locator for group in self.sets)
        longest = max(locators, key=lambda text: len(json.dumps(text)))
        _ = self.evidence(longest, self.fetched_at).key
        if not all(fits_key(*_claim_texts(item)) for item in readings):
            raise ValueError("the unit or language of a statement is too long for a key input")

    @property
    def version_text(self) -> str:
        """A record without a source version gets one version per fetch."""
        return self.version if self.version is not None else self.fetch_id

    @property
    def field_hashes(self) -> tuple[FieldHash, ...]:
        hashes = [
            FieldHash(
                field_id=item.field_id,
                digest=self._attributed(item.digest, stated=item.value is not None),
            )
            for item in self.statements
        ]
        for group in self.sets:
            field = group.field_hash()
            if self.citation is not None or self.parent is not None:
                items = tuple(
                    item.model_copy(update={"digest": self._attributed(item.digest)})
                    for item in field.items or ()
                )
                field = FieldHash(
                    field_id=group.field_id, digest=item_hash_digest(items), items=items
                )
            hashes.append(field)
        return tuple(sorted(hashes, key=lambda item: item.field_id))

    def _attributed(self, reading: str, *, stated: bool = True) -> str:
        """The digest of a reading with its citation and the record that it describes.

        The same value of a fragment that moved to another parent is a new reading. An empty statement
        describes nothing."""
        cited = self.citation
        if cited is not None:
            reading = digest((reading, cited.origin_uri, cited.source_id))
        if self.parent is None or not stated:
            return reading
        return digest((reading, self.parent.key))

    @property
    def observed_at(self) -> datetime:
        return self.citation.captured_at if self.citation else self.fetched_at

    @property
    def content_digest(self) -> str:
        return self._content_digest(self.field_hashes)

    @staticmethod
    def _content_digest(hashes: tuple[FieldHash, ...]) -> str:
        return digest([item.model_dump(mode="json") for item in hashes])

    def version_payload(self, *, parent_link_id: str | None = None) -> Version:
        hashes = self.field_hashes
        return Version(
            record=self.record,
            version=self.version_text,
            content_digest=self._content_digest(hashes),
            field_hashes=hashes,
            observed_at=self.fetched_at,
            source_updated_at=self.source_updated_at,
            fetch_id=self.fetch_id,
            archive_record_id=self.archive_record_id,
            code_digest=self.code_digest,
            parent_link_id=parent_link_id,
            blanks=self._blanks(),
        )

    def _blanks(self) -> Blanks | None:
        fields = [
            Blank(**item.model_dump(exclude={"value"}))
            for item in self.statements
            if item.value is None
        ]
        fields += [Blank(field_id=group.field_id, locator=group.locator) for group in self.sets]
        if not fields:
            return None
        return Blanks(
            origin_uri=self.origin_uri,
            locator_kind=self.locator_kind,
            rights=self.rights,
            contract_digest=self.contract_digest,
            assertion_type=self.assertion_type,
            evidence_class=self.evidence_class,
            citation=self.citation,
            fields=tuple(sorted(fields, key=lambda item: item.field_id)),
        )

    def evidence(self, locator: str, recorded_at: Instant) -> Evidence:
        cited = self.citation
        return Evidence(
            source_id=self.record.source,
            fetch_id=self.fetch_id,
            archive_record_id=self.archive_record_id,
            origin_uri=cited.origin_uri if cited else self.origin_uri,
            fetched_at=self.observed_at,
            locator_kind=self.locator_kind,
            locator=locator,
            rights=self.rights,
            code_digest=self.code_digest,
            contract_digest=self.contract_digest,
            curator=cited.curator if cited else None,
            cited_source_id=cited.source_id if cited else None,
            recorded_at=recorded_at,
        )
