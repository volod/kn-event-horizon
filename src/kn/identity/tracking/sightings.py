"""How further observations of a reading confirm its claim, or take its place after a withdrawal."""

from collections.abc import Sequence
from datetime import datetime

from kn.evidence.model import Claim, Confirmation, Evidence
from kn.evidence.records import Record
from kn.identity.tracking.blanks import Blanks
from kn.identity.tracking.delivery import Delivery, Reading, Statement
from kn.identity.tracking.order import Observation
from kn.identity.tracking.renewal import content, renewal
from kn.identity.tracking.slots import REMOVED, Baseline, Repeats, SlotKey
from kn.identity.tracking.stored import Stored, is_empty

# The evidence of an observation, its time, and what it states.
type Sighted = tuple[Evidence, datetime, Reading | Claim]


class Sightings:
    """The rows of repeated readings, in the order in which they are written."""

    def __init__(self, stored: Stored) -> None:
        self.stored = stored
        self.result: list[Record] = []

    def own(self, slot: SlotKey, seen: Observation, at: datetime) -> Sighted | None:
        """The observation as the delivery at hand states it, when it is the one of the delivery."""
        return None

    def add(self, slot: SlotKey, row: Claim | Confirmation) -> None:
        self.stored.add(slot, row)
        self.result.append(row)

    def sight(
        self,
        slot: SlotKey,
        key: str,
        version_id: str,
        evidence: Evidence,
        at: datetime,
        stated: Reading | Claim,
        *,
        barred: bool = False,
    ) -> None:
        """Confirm the claim that holds a place, or take the place when a withdrawal emptied it.

        A `barred` reading was purged, so its claim takes the place without its content.
        """
        holder = self.stored.holder(key)
        if holder is None:
            made = renewal(
                key,
                self.stored.ended(key),
                content(stated),
                evidence,
                slot=slot,
                record_id=self.stored.record_id,
                version_id=version_id,
                observed_at=at,
                recorded_at=evidence.recorded_at,
            )
            if barred:
                self.stored.withheld.add(made.key)
            row: Claim | Confirmation = made
        elif (holder.version_id, holder.fetch_id) == (version_id, evidence.fetch_id):
            # A repeated delivery meets the claim that it made.
            return
        else:
            row = Confirmation(
                claim_key=holder.key,
                source_version_id=version_id,
                evidence=evidence,
                observed_at=at,
                recorded_at=evidence.recorded_at,
            )
        self.add(slot, row)

    def repeat(
        self, slot: SlotKey, key: str, item: Repeats, at: datetime, claims: Sequence[Baseline]
    ) -> None:
        """The last observation of a restated reading. Those between the two change no rank.

        When the page of the claim is gone, the first kept one of them takes its place. One that a
        rebuild replays later does so then: the order of the pages decides, not that of the replay.
        """
        if item.digest == REMOVED:
            return
        if self.stored.holder(key) is None:
            for seen in item.items[1:]:
                if self._state(slot, key, item, seen, at, claims):
                    break
                if not self._is_gone(seen):
                    return
        if len(item.items) > 1:
            self._state(slot, key, item, item.items[-1], at, claims)

    def _state(
        self,
        slot: SlotKey,
        key: str,
        item: Repeats,
        seen: Observation,
        at: datetime,
        claims: Sequence[Baseline],
    ) -> bool:
        """Let an observation of a reading confirm its claim. False when nothing kept shows it."""
        time = max(at, seen.observed_at)
        found = self._sighted(slot, item, seen, time, claims)
        if found is None:
            return False
        evidence, observed, stated = found
        cited = evidence.model_copy(update={"recorded_at": time})
        self.sight(slot, key, seen.version_id, cited, observed, stated)
        return True

    def _is_gone(self, item: Observation) -> bool:
        return self.stored.index.is_withdrawn(item.archive_record_id)

    def _sighted(
        self,
        slot: SlotKey,
        item: Repeats,
        seen: Observation,
        at: datetime,
        claims: Sequence[Baseline],
    ) -> Sighted | None:
        """How an observation stated the reading, if its page is kept and what it says is known."""
        if (own := self.own(slot, seen, at)) is not None:
            return own
        if self._is_gone(seen):
            return None
        if is_empty(slot, item):
            blank = of_blanks(seen)
            stated = next(value for value in blank.statements if value.field_id == slot[0])
            return blank.evidence(stated.locator, at), blank.observed_at, stated
        value, row = (
            self.stored.value(slot, claims, item.digest),
            self.stored.observed(slot, seen),
        )
        return None if value is None or row is None else (row.evidence, row.observed_at, value)


def of_blanks(item: Observation) -> Delivery:
    """The empty statements of an observation, as the delivery that stated them."""
    version = item.version
    blanks = version.blanks
    if blanks is None:
        raise ValueError("the version states no field empty")
    return Delivery(
        record=version.record,
        ordering="fetch",
        fetch_id=item.fetch_id,
        archive_record_id=item.archive_record_id,
        fetched_at=item.observed_at,
        code_digest=version.code_digest,
        statements=tuple(Statement(**entry.model_dump()) for entry in blanks.fields),
        **{name: getattr(blanks, name) for name in Blanks.model_fields if name != "fields"},
    )
