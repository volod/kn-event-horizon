"""Claims and confirmations that a planned change set implies."""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from kn.evidence.model import Claim, Confirmation
from kn.evidence.records import Record
from kn.evidence.values import Missing
from kn.evidence.vocabulary import ChangeKind
from kn.identity.model import Change, FieldChange, Version
from kn.identity.tracking.blanks import Blanks
from kn.identity.tracking.changes import Emptied, Tracked
from kn.identity.tracking.delivery import Delivery, Reading, Statement
from kn.identity.tracking.slots import Baseline
from kn.review.model import Instant

# Change classes that create a claim, and the claim's change kind.
CLAIM_KINDS: dict[Change, ChangeKind] = {
    "added": "added",
    "changed": "changed",
    "emptied": "emptied",
    "removed": "emptied",
}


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


def evidence_rows(
    tracked: Tracked, delivery: Delivery, claims: ClaimIndex, recorded_at: Instant
) -> tuple[Record, ...]:
    """Claims and confirmations for the stated scalar fields and set members.

    A claim the version already made, for example before a later merge moved the record, is
    kept and not written again.
    """
    stated: dict[tuple[str, str | None], Reading] = {
        (item.field_id, None): item for item in delivery.statements
    }
    for group in delivery.sets:
        stated.update(((group.field_id, item.item_key), item) for item in group.items)
    removals = {group.field_id: Reading(locator=group.locator) for group in delivery.sets}
    rows = _Rows(tracked, delivery, claims, recorded_at)
    for change in tracked.changes:
        if change.change == "unchanged":
            rows.confirm(change, stated[change.slot])
        elif change.change in CLAIM_KINDS:
            removed = change.change == "removed"
            rows.claim(change, removals[change.field_id] if removed else stated[change.slot])
    for item in tracked.emptied:
        rows.restore(item)
    return tuple(rows.result)


class _Rows:
    def __init__(
        self, tracked: Tracked, delivery: Delivery, claims: ClaimIndex, recorded_at: Instant
    ) -> None:
        self.tracked = tracked
        self.delivery = delivery
        self.claims = claims
        self.recorded_at = recorded_at
        self.result: list[Record] = []

    def confirm(self, change: FieldChange, item: Reading) -> None:
        known = self.tracked.baseline.previous(change)
        assert known is not None
        self.result.append(
            Confirmation(
                claim_key=self._key(change, known),
                source_version_id=self.tracked.version_id,
                evidence=self.delivery.evidence(item.locator, self.recorded_at),
                observed_at=self.delivery.observed_at,
                recorded_at=self.recorded_at,
            )
        )

    def claim(self, change: FieldChange, item: Reading) -> None:
        """The claim of a change and, for a late value, the one that a newer version empties it with."""
        tracked = self.tracked
        assert tracked.change_set_id is not None
        made = (tracked.version_id, tracked.change_set_id)
        known = tracked.baseline.previous(change)
        at = self.recorded_at
        if change.emptied_by is not None and known is not None:
            # No claim is recorded before the one that it supersedes.
            at = max(at, known.recorded_at)
        following = tracked.baseline.following(change)
        precedes = None if following is None else self._key(change, following)
        key = self._stored(change, *made)
        if key is None:
            supersedes = None if known is None else self._key(change, known)
            kind = CLAIM_KINDS[change.change]
            key = self._write(
                self.delivery, made, tracked.kn_id, change, kind, item, supersedes, at, precedes
            )
        if change.emptied_by is not None:
            emptied = (change.emptied_by, tracked.change_set_id)
            if self._stored(change, *emptied) is None:
                self._empty(change, emptied, tracked.kn_id, key, at, precedes)

    def restore(self, item: Emptied) -> None:
        """The claim that emptied a late value, whose own page was withdrawn and cannot replay.

        The change set of a late version makes this claim, unless only the identity of its value is
        left. The scheduled claim that both come before has to be stored first.
        """
        change, claim, after = item.change, item.claim, item.following
        late = None if claim.empties is None else self._baseline(change, claim.empties)
        precedes = None if after is None else self._baseline(change, after)
        if late is None or (after is not None and precedes is None):
            return
        if self._baseline(change, claim) is None:
            made = (claim.version_id, claim.change_set_id)
            self._empty(change, made, item.owner, late, claim.recorded_at, precedes)

    def _key(self, change: FieldChange, known: Baseline) -> str:
        key = self._baseline(change, known)
        if key is None:
            raise MissingPredecessor(
                f"the record's previous claim for {change.field_id} is missing; "
                "track its earlier versions first"
            )
        return key

    def _baseline(self, change: FieldChange, known: Baseline) -> str | None:
        return self._stored(change, known.version_id, known.change_set_id)

    def _empty(
        self,
        change: FieldChange,
        made: tuple[str, str],
        kn_id: str,
        supersedes: str,
        at: datetime,
        precedes: str | None,
    ) -> str:
        """The claim of a recorded version that left the field or set member empty."""
        version = self.tracked.emptying[made[0]]
        delivery = _of_blanks(version)
        item = next(item for item in delivery.statements if item.field_id == change.field_id)
        at = max(at, version.observed_at)
        kind: ChangeKind = "emptied"
        return self._write(delivery, made, kn_id, change, kind, item, supersedes, at, precedes)

    def _stored(self, change: FieldChange, version_id: str, change_set_id: str) -> str | None:
        """The one claim that a change set made for a version's slot; two of them are refused."""
        record_id = self.delivery.record.record_id
        keys = self.claims.stored_claims(
            record_id, change.field_id, version_id, change_set_id, change.item_key
        )
        if len(keys) > 1:
            raise ValueError(f"a record version holds several claims for {change.field_id}")
        return keys[0] if keys else None

    def _write(
        self,
        delivery: Delivery,
        made: tuple[str, str],
        kn_id: str,
        change: FieldChange,
        kind: ChangeKind,
        item: Reading,
        supersedes: str | None,
        at: datetime,
        precedes: str | None = None,
    ) -> str:
        version_id, change_set_id = made
        claim = Claim(
            kn_id=kn_id,
            field_id=change.field_id,
            source_item_key=change.item_key,
            conditions=item.conditions,
            source_id=delivery.record.source,
            record_id=delivery.record.record_id,
            source_version_id=version_id,
            change_set_id=change_set_id,
            change_kind=kind,
            supersedes=supersedes,
            precedes=precedes,
            evidence=delivery.evidence(item.locator, at),
            original_value=item.original_value,
            original_unit=item.original_unit,
            value=item.value or Missing(reason="source_empty"),
            assertion_type=delivery.assertion_type,
            evidence_class=delivery.evidence_class,
            event=item.event,
            published=item.published,
            valid_from=item.valid_from,
            valid_to=item.valid_to,
            # A value that starts later stays marked, because an earlier one can still arrive.
            revision_kind=item.revision_kind if supersedes or item.scheduled else None,
            observed_at=delivery.observed_at,
            recorded_at=at,
        )
        self.result.append(claim)
        return claim.key


def _of_blanks(version: Version) -> Delivery:
    """The empty statements of a recorded version, as the delivery that stated them."""
    blanks = version.blanks
    if blanks is None:
        raise ValueError("the version states no field empty")
    return Delivery(
        record=version.record,
        ordering="fetch",
        fetch_id=version.fetch_id,
        archive_record_id=version.archive_record_id,
        fetched_at=version.observed_at,
        code_digest=version.code_digest,
        statements=tuple(Statement(**item.model_dump()) for item in blanks.fields),
        **{name: getattr(blanks, name) for name in Blanks.model_fields if name != "fields"},
    )
