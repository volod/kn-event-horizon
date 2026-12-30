"""Claims and confirmations that a planned change set implies."""

from dataclasses import dataclass

from kn.evidence.records import Record
from kn.evidence.vocabulary import ChangeKind
from kn.identity.model import Change, FieldChange
from kn.identity.tracking.chain import Chains, Link
from kn.identity.tracking.changes import Tracked
from kn.identity.tracking.delivery import Delivery, Reading
from kn.identity.tracking.stored import ClaimIndex, MissingPredecessor
from kn.review.model import Instant

__all__ = ["ClaimIndex", "MissingPredecessor", "evidence_rows"]

# Change classes that create a claim, and the claim's change kind.
CLAIM_KINDS: dict[Change, ChangeKind] = {
    "added": "added",
    "changed": "changed",
    "emptied": "emptied",
    "removed": "emptied",
}


@dataclass(frozen=True)
class Rows:
    """The rows of a delivery, and the keys of those claims whose purged content stays out."""

    result: tuple[Record, ...]
    withheld: frozenset[str] = frozenset()


def evidence_rows(
    tracked: Tracked, delivery: Delivery, claims: ClaimIndex, recorded_at: Instant
) -> Rows:
    """Claims and confirmations for the stated scalar fields and set members.

    A claim the version already made, for example before a later merge moved the record, is
    kept and not written again.
    """
    rows = _Rows(tracked, delivery, claims, recorded_at)
    for change in tracked.changes:
        if change.change == "unchanged":
            rows.confirm(change)
        elif change.change in CLAIM_KINDS:
            rows.change(change)
    for later in tracked.later:
        rows.complete(later)
    return Rows(tuple(rows.result), frozenset(rows.stored.withheld))


class _Rows(Chains):
    def __init__(
        self, tracked: Tracked, delivery: Delivery, claims: ClaimIndex, recorded_at: Instant
    ) -> None:
        super().__init__(tracked, delivery, claims, recorded_at)
        self.removals = {group.field_id: Reading(locator=group.locator) for group in delivery.sets}

    def confirm(self, change: FieldChange) -> None:
        tracked, slot = self.tracked, change.slot
        known = tracked.baseline
        if tracked.outcome == "seen":
            claim = known.at(slot, tracked.item.event_id)
        else:
            claim = known.place(slot, tracked.before).repeated(change.current_hash)
        assert claim is not None
        claims = known.claims(slot)
        # The same reading can be stored under a claim before a missing one that states it again.
        place = next(at for at, item in enumerate(claims) if item is claim)
        key = self.stored.beside(slot, claims[place::-1])
        if key is not None:
            stated = self.stated[slot]
            evidence = self.delivery.evidence(stated.locator, self.recorded_at)
            observed = self.delivery.observed_at
            barred = self._is_barred(change)
            self.sight(slot, key, tracked.version_id, evidence, observed, stated, barred=barred)

    def _is_barred(self, change: FieldChange) -> bool:
        if change.change == "removed" or self.stated[change.slot].value is None:
            return False
        page = self.delivery.archive_record_id
        return self.stored.is_barred(self.tracked.baseline, change.slot, change.current_hash, page)

    def change(self, change: FieldChange) -> None:
        """The claim of a change and, after a late one, those that state newer readings again."""
        tracked, slot = self.tracked, change.slot
        assert tracked.change_set_id is not None
        known = tracked.baseline
        made = known.made(change, tracked.change_set_id, tracked.item, tracked.before)
        claims = known.claims(slot)
        supersedes = self.stored.beside(slot, claims[: made.place.index][::-1])
        at = self.recorded_at
        if tracked.before is not None and made.place.previous is not None:
            # No claim is recorded before the one that it supersedes.
            at = max(at, made.place.previous.recorded_at)
        key = self.stored.key(slot, made.claim)
        item = self.removals[slot[0]] if change.change == "removed" else self.stated[slot]
        first = (
            Link(key)
            if key is not None
            else self.claim(
                self.delivery,
                slot,
                item,
                made.claim,
                tracked.kn_id,
                supersedes,
                at,
                CLAIM_KINDS[change.change],
            )
        )
        if first.claim is not None and self._is_barred(change):
            self.stored.withheld.add(first.key)
        self.chain(slot, made, tracked.kn_id, claims, supersedes, first, at)
