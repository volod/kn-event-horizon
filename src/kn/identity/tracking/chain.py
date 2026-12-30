"""The claims of a slot around a late one: its own, and those that state newer readings again."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from kn.evidence.model import Claim, Confirmation, Evidence
from kn.evidence.records import Record
from kn.evidence.values import Missing
from kn.evidence.vocabulary import ChangeKind
from kn.identity.tracking.blanks import Blanks
from kn.identity.tracking.changes import Tracked
from kn.identity.tracking.delivery import Delivery, Reading, Statement
from kn.identity.tracking.late import Later
from kn.identity.tracking.order import Observation
from kn.identity.tracking.slots import REMOVED, Baseline, Made, Repeats, SlotKey
from kn.identity.tracking.stored import ClaimIndex, MissingPredecessor, Stored, is_empty
from kn.review.model import Instant


@dataclass(frozen=True)
class Link:
    """One claim of a chain: its key, and the claim itself while it is not stored."""

    key: str
    claim: Claim | None = None


class Chains:
    """The rows of one delivery, in the order in which they are written."""

    def __init__(
        self, tracked: Tracked, delivery: Delivery, claims: ClaimIndex, recorded_at: Instant
    ) -> None:
        self.tracked = tracked
        self.delivery = delivery
        self.stored = Stored(delivery.record.record_id, claims)
        self.recorded_at = recorded_at
        self.stated: dict[SlotKey, Reading] = {
            (item.field_id, None): item for item in delivery.statements
        }
        for group in delivery.sets:
            self.stated.update(((group.field_id, item.item_key), item) for item in group.items)
        self.result: list[Record] = []

    def add(self, slot: SlotKey, row: Claim | Confirmation) -> None:
        self.stored.add(slot, row)
        self.result.append(row)

    def sight(
        self, slot: SlotKey, key: str, version_id: str, evidence: Evidence, at: datetime
    ) -> None:
        row = Confirmation(
            claim_key=key,
            source_version_id=version_id,
            evidence=evidence,
            observed_at=at,
            recorded_at=evidence.recorded_at,
        )
        self.add(slot, row)

    def complete(self, later: Later) -> None:
        """What a late claim left to newer observations and its own replay cannot write.

        The change set of the late version writes these claims, unless its page was withdrawn. Then
        only the identity of its claim is left. The page that first stated a value can be gone too,
        and then only the replay of the page that repeats the value still states it.
        """
        slot, made = later.slot, later.made
        beside = (*later.claims, *(claim for claim, _ in made.restated))
        if any(
            (claim.version_id, claim.change_set_id) in later.waiting
            and self.stored.key(slot, claim) is None
            for claim in beside
        ):
            # The page of a claim beside the late one replays later and completes the rest.
            return
        key = self.stored.key(slot, made.claim)
        before = later.claims[: made.place.index][::-1]
        if key is None:
            (_, item), *_ = made.restated
            if not before or self.stored.value(slot, later.claims, item.digest) is not None:
                return
        try:
            supersedes = self.stored.beside(slot, before)
            first = None if key is None else Link(key)
            at = made.claim.recorded_at
            self.chain(slot, made, later.owner, later.claims, supersedes, first, at)
        except MissingPredecessor:
            # The claim beside the late one is not replayed yet. Its replay completes the rest.
            return

    def chain(
        self,
        slot: SlotKey,
        made: Made,
        kn_id: str,
        claims: Sequence[Baseline],
        supersedes: str | None,
        first: Link | None,
        at: datetime,
    ) -> None:
        """Write a late claim and those after it, each with the one that it comes before.

        A reading that is stated again supersedes the claim before the late one, which its own replay
        knows too. Without such a claim it supersedes the late one.
        """
        chain, again = self._links(slot, made, kn_id, claims, supersedes, first, at)
        following = self.stored.beside(slot, claims[made.place.index :])
        if supersedes is None:
            after = dict.fromkeys((link.key for link in chain[:-1]), None)
        else:
            after = {link.key: chain[place].key for place, link in enumerate(chain[:-1], 1)}
        # The claim that another one names is written first.
        for link in chain if supersedes is None else reversed(chain):
            if link.claim is not None:
                precedes = after.get(link.key, following)
                self.add(slot, link.claim.model_copy(update={"precedes": precedes}))
        for key, item, time in again:
            self._repeat(slot, key, item, time)

    def _links(
        self,
        slot: SlotKey,
        made: Made,
        kn_id: str,
        claims: Sequence[Baseline],
        supersedes: str | None,
        first: Link | None,
        at: datetime,
    ) -> tuple[list[Link], list[tuple[str, Repeats, datetime]]]:
        """The late claim with those that state a reading again, and what each of them repeats."""
        chain = [] if first is None else [first]
        again: list[tuple[str, Repeats, datetime]] = []
        previous = supersedes
        for baseline, item in made.restated:
            if supersedes is None and chain:
                previous = chain[-1].key
            time = max(at, item.first.observed_at)
            key = self.stored.key(slot, baseline)
            link = (
                Link(key)
                if key is not None
                else self._restated(slot, claims, baseline, item, kn_id, previous, time)
            )
            if link is not None:
                chain.append(link)
                again.append((link.key, item, time))
        return chain, again

    def _restated(
        self,
        slot: SlotKey,
        claims: Sequence[Baseline],
        baseline: Baseline,
        item: Repeats,
        kn_id: str,
        supersedes: str | None,
        at: datetime,
    ) -> Link | None:
        """The claim by which a newer observation states its reading again after a late one."""
        kind: ChangeKind = "changed"
        if is_empty(slot, item):
            blank = _of_blanks(item.first)
            stated = next(value for value in blank.statements if value.field_id == slot[0])
            return self.claim(blank, slot, stated, baseline, kn_id, supersedes, at, "emptied")
        if item.first.event_id == self.tracked.item.event_id:
            own = self.stated[slot]
            return self.claim(self.delivery, slot, own, baseline, kn_id, supersedes, at, kind)
        value, row = (
            self.stored.value(slot, claims, item.digest),
            self.stored.observed(slot, item.first),
        )
        if value is None or row is None:
            return None
        changes = {
            "kn_id": kn_id,
            "source_version_id": baseline.version_id,
            "change_set_id": baseline.change_set_id,
            "change_kind": kind,
            "supersedes": supersedes,
            "precedes": None,
            "revision_kind": value.revision_kind if value.revision_kind == "scheduled" else None,
            "evidence": row.evidence.model_copy(update={"recorded_at": at}),
            "observed_at": row.observed_at,
            "recorded_at": at,
        }
        claim = Claim.model_validate({**dict(value), **changes})
        return Link(claim.key, claim)

    def _repeat(self, slot: SlotKey, key: str, item: Repeats, at: datetime) -> None:
        """The last observation of a restated reading. Those between the two change no rank."""
        last = item.last
        if last.event_id == item.first.event_id or item.digest == REMOVED:
            return
        at = max(at, last.observed_at)
        if last.event_id == self.tracked.item.event_id:
            evidence = self.delivery.evidence(self.stated[slot].locator, at)
            observed = self.delivery.observed_at
        elif is_empty(slot, item):
            blank = _of_blanks(last)
            stated = next(value for value in blank.statements if value.field_id == slot[0])
            evidence, observed = blank.evidence(stated.locator, at), blank.observed_at
        elif (row := self.stored.observed(slot, last)) is not None:
            evidence, observed = row.evidence, row.observed_at
        else:
            return
        cited = evidence.model_copy(update={"recorded_at": at})
        self.sight(slot, key, last.version_id, cited, observed)

    def claim(
        self,
        delivery: Delivery,
        slot: SlotKey,
        item: Reading,
        baseline: Baseline,
        kn_id: str,
        supersedes: str | None,
        at: datetime,
        kind: ChangeKind,
    ) -> Link:
        # A value that starts later stays marked, because an earlier one can still arrive.
        marked = item.scheduled or (supersedes is not None and not baseline.restated)
        claim = Claim(
            kn_id=kn_id,
            field_id=slot[0],
            source_item_key=slot[1],
            conditions=item.conditions,
            source_id=delivery.record.source,
            record_id=delivery.record.record_id,
            source_version_id=baseline.version_id,
            change_set_id=baseline.change_set_id,
            change_kind=kind,
            supersedes=supersedes,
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
            revision_kind=item.revision_kind if marked else None,
            observed_at=delivery.observed_at,
            recorded_at=at,
        )
        return Link(claim.key, claim)


def _of_blanks(item: Observation) -> Delivery:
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
