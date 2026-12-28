"""Assign a split object's claims by the source link that carries them."""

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
    # A replacement link of the record may have been assigned during the split.
    link = holding.event.payload
    assert isinstance(link, Link)
    owner = state.link_owner(link.record)
    return owner if owner in owners and owner in terminals else None


def claim_owner(state: State, kn_id: str, record_id: str, version_id: str) -> str | None:
    """The current object of a claim that was recorded about `kn_id`, or none after a split."""
    terminals = state.resolve(kn_id)
    if len(terminals) == 1:
        return terminals[0]
    return claim_successor(state, record_id, version_id, terminals)


def claim_successor(
    state: State, record_id: str, version_id: str, terminals: tuple[str, ...]
) -> str | None:
    """The one successor of a split object that holds the source of a claim."""
    link = carrying_link(state, record_id, version_id)
    if link is not None:
        return link_successor(state, link, terminals)
    record = state.records.get(record_id)
    owner = None if record is None else state.link_owner(record)
    return owner if owner in terminals else None
