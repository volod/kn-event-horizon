"""What the evidence tables hold about the claims of one record."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol

from kn.evidence.model import Claim, Confirmation
from kn.identity.tracking.order import Observation
from kn.identity.tracking.slots import REMOVED, Baseline, Fields, Made, Repeats, SlotKey


class MissingPredecessor(ValueError):
    """The claim that a change follows is not stored; its record's earlier versions come first."""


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
        """A stored claim with its value, unless its page was withdrawn and it was not restored."""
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

    def add(self, slot: SlotKey, row: Claim | Confirmation) -> None:
        self.seen.setdefault((slot, row.source_version_id, row.evidence.fetch_id), row)
        if isinstance(row, Claim):
            self.made[slot, row.source_version_id, row.change_set_id] = row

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
            made = self.made.get((slot, claim.version_id, claim.change_set_id))
            key = self.key(slot, claim)
            found = made if made is not None or key is None else self.index.claim(key)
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
