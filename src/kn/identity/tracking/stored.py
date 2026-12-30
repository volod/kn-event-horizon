"""What the evidence tables hold about the claims of one record."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from kn.evidence.model import Claim, Confirmation
from kn.evidence.vocabulary import AssertionType, EvidenceClass, RevisionKind
from kn.identity.tracking.order import Observation
from kn.identity.tracking.slots import REMOVED, Baseline, Fields, Made, Repeats, SlotKey, reading

# The record, field and set member of a claim.
type Slot = tuple[str, str, str | None]


class MissingPredecessor(ValueError):
    """The claim that a change follows is not stored; its record's earlier versions come first."""


@dataclass(frozen=True, slots=True)
class Holder:
    """The claim that holds a place with its content, and the observation that made it."""

    key: str
    version_id: str
    fetch_id: str


class Ended(Protocol):
    """What a claim without its content still tells: its place, and how its source stated it."""

    @property
    def kn_id(self) -> str: ...
    @property
    def supersedes(self) -> str | None: ...
    @property
    def precedes(self) -> str | None: ...
    @property
    def revision_kind(self) -> RevisionKind | None: ...
    @property
    def assertion_type(self) -> AssertionType: ...
    @property
    def evidence_class(self) -> EvidenceClass: ...
    @property
    def recorded_at(self) -> datetime: ...


class ClaimIndex(Protocol):
    def stored_claims(
        self,
        record_id: str,
        field_id: str,
        version_id: str,
        change_set_id: str,
        item_key: str | None,
    ) -> Sequence[str]:
        """Every stored claim that a change set made for a version's scalar field or set member."""
        ...

    def claim(self, claim_key: str) -> Claim | None:
        """A stored claim with its value, or the one that renews it after a withdrawal, if any."""
        ...

    def holder(self, claim_key: str) -> Holder | None:
        """What `claim` finds, without its value."""
        ...

    def withdrawn(self, claim_key: str) -> Ended | None:
        """The place of a withdrawn claim."""
        ...

    def is_withdrawn(self, archive_record_id: str) -> bool:
        """Whether a capture is gone, so that nothing can cite it."""
        ...

    def bars(self, purged_record_id: str, archive_record_id: str, slot: Slot) -> bool:
        """Whether the first capture was purged and the second one may not state its slot again."""
        ...

    def observed(
        self, record_id: str, field_id: str, item_key: str | None, version_id: str, fetch_id: str
    ) -> Claim | Confirmation | None:
        """A row by which a fetch of a version stated the slot."""
        ...


@dataclass(frozen=True)
class Stored:
    """The claims of one record, found by what the journal says about them.

    The rows that a delivery adds count too, before they are written.
    """

    record_id: str
    index: ClaimIndex
    # By slot, version and change set, and by slot, version and fetch.
    made: dict[tuple[SlotKey, str, str | None], Claim] = field(default_factory=dict)
    seen: dict[tuple[SlotKey, str, str], Claim | Confirmation] = field(default_factory=dict)
    # By place: the claims with content, and what is left of those whose page is gone.
    held: dict[str, Claim] = field(default_factory=dict)
    left: dict[str, Ended] = field(default_factory=dict)
    # New claims whose content was purged before, by key. They keep only their place.
    withheld: set[str] = field(default_factory=set)

    def add(self, slot: SlotKey, row: Claim | Confirmation) -> None:
        self.seen.setdefault((slot, row.source_version_id, row.evidence.fetch_id), row)
        if isinstance(row, Claim):
            self.made[slot, row.source_version_id, row.change_set_id] = row
            page = row.evidence.archive_record_id
            gone = row.key in self.withheld or (page is not None and self.index.is_withdrawn(page))
            if gone:
                self.left[row.place] = row
            else:
                self.held[row.place] = row

    def holder(self, key: str) -> Holder | None:
        """The claim that holds the place of this one with its content."""
        if (found := self.held.get(key)) is not None:
            return Holder(found.key, found.source_version_id, found.evidence.fetch_id)
        return None if key in self.left else self.index.holder(key)

    def is_barred(self, known: Fields, slot: SlotKey, stated: str | None, page: str) -> bool:
        """Whether a page brings back a reading that was purged and that no kept capture states."""
        if stated is None or stated == REMOVED:
            return False
        barred = any(
            reading(item.version, slot) == stated
            and self.index.bars(item.archive_record_id, page, (self.record_id, *slot))
            for item in known.timeline
        )
        return barred and self.value(slot, known.claims(slot), stated) is None

    def ended(self, key: str) -> Ended:
        """The place of a claim that no content holds."""
        found = self.left.get(key) or self.index.withdrawn(key)
        if found is None:
            raise ValueError(f"claim {key} has neither content nor a withdrawn place")
        return found

    def key(self, slot: SlotKey, claim: Baseline) -> str | None:
        """The one claim that a change set made for a version's slot; two of them are refused."""
        field_id, item_key = slot
        made = self.made.get((slot, claim.version_id, claim.change_set_id))
        if made is not None:
            return made.key
        keys = self.index.stored_claims(
            self.record_id, field_id, claim.version_id, claim.change_set_id, item_key
        )
        if len(keys) > 1:
            raise ValueError(f"a record version holds several claims for {field_id}")
        return keys[0] if keys else None

    def beside(self, slot: SlotKey, claims: Sequence[Baseline]) -> str | None:
        """The first stored claim of those on one side of a place, the nearest one first.

        A claim that states a reading again is missing when nothing kept its value after a
        withdrawal. The next one then stands beside the place.
        """
        for claim in claims:
            if (key := self.key(slot, claim)) is not None:
                return key
            if not claim.restated:
                raise MissingPredecessor(
                    f"the record's previous claim for {slot[0]} is missing; "
                    "track its earlier versions first"
                )
        return None

    def value(self, slot: SlotKey, claims: Sequence[Baseline], digest: str) -> Claim | None:
        """A stored claim with this reading. The hash of a reading binds everything it states."""
        for claim in reversed(claims):
            if claim.digest != digest:
                continue
            if (key := self.key(slot, claim)) is None:
                continue
            found = self.held.get(key) or self.index.claim(key)
            if found is not None:
                return found
        return None

    def observed(self, slot: SlotKey, item: Observation) -> Claim | Confirmation | None:
        added = self.seen.get((slot, item.version_id, item.fetch_id))
        return added or self.index.observed(self.record_id, *slot, item.version_id, item.fetch_id)

    def restatable(self, known: Fields, slot: SlotKey, made: Made) -> bool:
        """Whether every newer reading of a late change can be stated again."""
        return all(
            is_empty(slot, item)
            or (
                self.observed(slot, item.first) is not None
                and self.value(slot, known.claims(slot), item.digest) is not None
            )
            for _, item in made.restated
        )


def is_empty(slot: SlotKey, item: Repeats) -> bool:
    """Whether the observations leave the slot empty. The journal keeps the evidence of that."""
    return item.digest == REMOVED or not item.first.version.holds(*slot)
