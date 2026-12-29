"""The claims of one record by field and set member, as its journaled change sets give them."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Self

from kn.identity.model import ChangeSet, FieldChange, SourceKey, Version
from kn.identity.state import State
from kn.review.model import digest

# A removed member has no current reading hash. This baseline distinguishes its removal from
# any stated value so a later re-addition can supersede the removal, even with identical content.
REMOVED = digest({"removed": True})
_WITHOUT_EFFECT = frozenset({"not_stated", "outdated"})


@dataclass(frozen=True)
class Baseline:
    """One claim of a field or set member, by its version and the change set that made it."""

    digest: str
    version_id: str
    change_set_id: str
    recorded_at: datetime
    # For an emptied claim, the claim that it supersedes.
    empties: Self | None = None


@dataclass
class Slot:
    """The claims of one field or set member, each before the one that replaces it."""

    claims: list[Baseline] = field(default_factory=list)
    # The claim that each version made or repeated.
    stated: dict[str, Baseline] = field(default_factory=dict)

    @property
    def latest(self) -> Baseline | None:
        return self.claims[-1] if self.claims else None

    def before(self, claim: Baseline) -> Baseline | None:
        place = self._place(claim)
        return self.claims[place - 1] if place else None

    def insert(self, claim: Baseline, following: Baseline | None) -> None:
        place = len(self.claims) if following is None else self._place(following)
        self.claims.insert(place, claim)
        self.stated[claim.version_id] = claim

    def _place(self, claim: Baseline) -> int:
        return next(place for place, item in enumerate(self.claims) if item is claim)


@dataclass
class Fields:
    slots: dict[str, dict[str | None, Slot]] = field(default_factory=dict)
    sets: set[str] = field(default_factory=set)

    def previous(self, change: FieldChange) -> Baseline | None:
        """The claim that a change confirms or replaces, if any."""
        slot = self.slots.get(change.field_id, {}).get(change.item_key, Slot())
        if change.compared_with is None:
            return slot.latest
        newer = slot.stated[change.compared_with]
        repeats = change.change == "unchanged" and change.current_hash == newer.digest
        return newer if repeats else slot.before(newer)

    def following(self, change: FieldChange) -> Baseline | None:
        """The scheduled claim that a late one comes before, if any."""
        if change.compared_with is None or change.change == "unchanged":
            return None
        return self.slots[change.field_id][change.item_key].stated[change.compared_with]

    def latest(self, field_id: str) -> dict[str | None, Baseline]:
        slots = self.slots.get(field_id, {})
        return {key: slot.latest for key, slot in slots.items() if slot.latest is not None}

    def apply(self, change_set_id: str, made: ChangeSet, versions: Mapping[str, Version]) -> None:
        version = versions[made.version_id]
        outdated = {item.field_id for item in made.changes if item.change == "outdated"}
        stated = {item.field_id for item in version.field_hashes if item.items is not None}
        self.sets.update(stated - outdated)
        for change in made.changes:
            if change.change in _WITHOUT_EFFECT:
                continue
            before = self.previous(change)
            slots = self.slots.setdefault(change.field_id, {})
            slot = slots.setdefault(change.item_key, Slot())
            if change.change == "unchanged":
                assert before is not None
                slot.stated[made.version_id] = before
                continue
            following = self.following(change)
            claim = _claimed(change_set_id, made.version_id, version.observed_at, change, before)
            slot.insert(claim, following)
            if change.emptied_by is not None:
                claim = _emptied(claim, change, versions[change.emptied_by])
                slot.insert(claim, following)
            # A set replaces the single value that the field had before.
            if claim.digest == REMOVED and change.item_key is None:
                del slots[None]


def _claimed(
    change_set_id: str, version_id: str, at: datetime, change: FieldChange, before: Baseline | None
) -> Baseline:
    """The claim that a version makes for a field or set member after the claim `before` it."""
    if change.emptied_by is not None and before is not None:
        at = max(at, before.recorded_at)
    empties = before if change.change in {"emptied", "removed"} else None
    return Baseline(change.current_hash or REMOVED, version_id, change_set_id, at, empties)


def _emptied(claim: Baseline, change: FieldChange, newer: Version) -> Baseline:
    """The claim of a newer version that empties a late value at once."""
    assert change.emptied_by is not None
    stated = newer.stated(change.field_id)
    return Baseline(
        REMOVED if stated is None or stated.items is not None else stated.digest,
        change.emptied_by,
        claim.change_set_id,
        max(claim.recorded_at, newer.observed_at),
        claim,
    )


def change_sets(state: State, record: SourceKey) -> list[str]:
    """The change sets of a record in journal order.

    An interrupted version gets its own after those of versions that arrived later.
    """
    made = (
        state.version_changes.get(key) for key in state.record_versions.get(record.record_id, ())
    )
    return sorted((key for key in made if key is not None), key=state.positions.__getitem__)


def baseline(state: State, record: SourceKey, at: int | None = None) -> Fields:
    """The claims as of a journal position, including removals for re-additions."""
    known = Fields()
    for key in change_sets(state, record):
        if at is None or state.positions[key] < at:
            known.apply(key, state.changes[key], state.versions)
    return known
