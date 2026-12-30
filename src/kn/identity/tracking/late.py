"""The late claims that a repeated delivery finds after it in the journal, and who owns a claim."""

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass

from kn.identity.model import Version
from kn.identity.state import State
from kn.identity.tracking.delivery import Delivery
from kn.identity.tracking.order import Observation
from kn.identity.tracking.slots import Baseline, History, Made, SlotKey


class UnlinkedRecord(ValueError):
    """A new delivery has no active link to give its claims an owner."""


@dataclass(frozen=True)
class Later:
    """A late claim after which newer observations state their reading again."""

    slot: SlotKey
    made: Made
    owner: str
    # The claims of the slot before the late one.
    claims: tuple[Baseline, ...]
    # The version and change set of each claim whose own page a rebuild replays later.
    waiting: frozenset[tuple[str, str]] = frozenset()


def claim_owner(state: State, delivery: Delivery, before: int | None) -> tuple[str, str | None]:
    """Return the claim owner and the parent link used for a fragment, if any."""
    if before is not None:
        recorded = state.events[before - 1].payload
        if isinstance(recorded, Version) and recorded.parent_link_id is not None:
            parent = state.holdings[recorded.parent_link_id]
            return parent.owner_before(before), recorded.parent_link_id
    if (kn_id := state.link_owner(delivery.record, before)) is not None:
        return kn_id, None
    if delivery.parent is not None:
        holding = state.record_link(delivery.parent, before)
        if holding is not None:
            kn_id = holding.kn_id if before is None else holding.owner_before(before)
            return kn_id, holding.event.event_id
    raise UnlinkedRecord("link the record or its parent record before tracking its changes")


def later_claims(state: State, delivery: Delivery, position: int) -> Iterator[Later]:
    """The late claims after a journal position that made newer observations state theirs again."""
    history = History.until(state, delivery.record, position + 1)
    waiting: dict[SlotKey, set[tuple[str, str]]] = defaultdict(set)
    while (key := history.following()) is not None:
        made = state.changes.get(key)
        restated = () if made is None else [item for item in made.changes if item.restated_by]
        for change in restated:
            assert made is not None
            item = Observation.recorded(state, made.version_id)
            found = history.known.made(change, key, item, made.before)
            waiting[change.slot].update(
                (claim.version_id, claim.change_set_id)
                for claim, again in found.restated
                if state.positions[again.first.event_id] > position
            )
            yield Later(
                change.slot,
                found,
                claim_owner(state, delivery, state.positions[made.version_id])[0],
                tuple(history.known.claims(change.slot)),
                frozenset(waiting[change.slot]),
            )
        history.advance()
