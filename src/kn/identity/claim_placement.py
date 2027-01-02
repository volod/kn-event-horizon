"""Assign a split object's claims by the source link that carries them."""

from kn.identity.events import Event
from kn.identity.model import Link
from kn.identity.state import Holding, State


def carrying_link(state: State, record_id: str, version_id: str) -> Holding | None:
    """The link that carried a source version: its recorded parent link, or the link of its record."""
    version = state.versions.get(version_id)
    if version is None or version.record.record_id != record_id:
        return None
    if version.parent_link_id is not None:
        return state.holdings[version.parent_link_id]
    return state.record_link(version.record, before=state.positions[version_id])


def link_successor(state: State, holding: Holding, terminals: tuple[str, ...]) -> str | None:
    """Follow an assigned link, even if a later relink closed it."""
    owners = state.resolve(holding.kn_id)
    if len(owners) == 1 and owners[0] in terminals:
        return owners[0]
    # The split assigned a replacement link of the record, or a person chose the successor later.
    link = holding.event.payload
    assert isinstance(link, Link)
    for later in reversed(state.links(link.record)):
        chosen = state.resolve(later.kn_id)
        if len(chosen) == 1 and chosen[0] in terminals and _is_choice(state, holding, later):
            return chosen[0]
    return None


def _is_choice(state: State, holding: Holding, later: Holding) -> bool:
    """Whether a link names a successor of the object that held an earlier link.

    It still counts after it has ended, so only a new link gives claims to a successor and a
    retirement takes none away. A link that ended before its object was a successor chose nothing.
    """
    if later.ended_sequence is None:
        return True
    since = _successor_since(state, holding.kn_id, later.kn_id)
    return since is not None and later.ended_sequence > since


def _successor_since(state: State, kn_id: str, successor: str) -> int | None:
    """The journal sequence at which one object became a successor of another, or none."""
    since: list[int] = []
    known, pending = {kn_id}, [kn_id]
    while pending:
        item = state.objects[pending.pop()]
        if successor in item.successors:
            since.append(item.succeeded_at)
        found = set(item.successors) - known
        known |= found
        pending.extend(found)
    return min(since, default=None)


def chosen_later(state: State, link: Event) -> frozenset[str]:
    """The split objects whose claims a new link can give to one of their successors."""
    assert isinstance(link.payload, Link)
    former = {
        item.kn_id
        for item in state.links(link.payload.record)
        if item.event.sequence < link.sequence
    }
    return frozenset(kn_id for kn_id in former if len(state.resolve(kn_id)) > 1)


def claim_owner(state: State, kn_id: str, record_id: str, version_id: str) -> str | None:
    """The current object of a claim that was recorded about `kn_id`, or none after a split."""
    terminals = state.resolve(kn_id)
    if len(terminals) == 1:
        return terminals[0]
    return claim_successor(state, record_id, version_id, terminals)


def record_owner(state: State, kn_id: str, record_id: str) -> str:
    """The current object of what a record states about `kn_id`, without a version of the record.

    After a split the latest link of the record that names a successor decides. Without one the split
    object keeps it, because nothing says which successor is meant.
    """
    terminals = state.resolve(kn_id)
    if len(terminals) == 1:
        return terminals[0]
    record = state.records.get(record_id)
    for link in reversed(() if record is None else state.links(record)):
        chosen = state.resolve(link.kn_id)
        if len(chosen) == 1 and chosen[0] in terminals:
            return chosen[0]
    return kn_id


def claim_successor(
    state: State, record_id: str, version_id: str, terminals: tuple[str, ...]
) -> str | None:
    """The one successor of a split object that holds the source of a claim."""
    link = carrying_link(state, record_id, version_id)
    return None if link is None else link_successor(state, link, terminals)
