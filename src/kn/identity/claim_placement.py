"""Assign a split object's claims by the source link that carries them."""

from kn.identity.model import Link
from kn.identity.state import Holding, State


def fragment_parent(state: State, record_id: str, version_id: str) -> Holding | None:
    """Read the parent link recorded for this fragment version."""
    version = state.versions.get(version_id)
    if version is None or version.record.record_id != record_id or version.parent_link_id is None:
        return None
    return state.holdings[version.parent_link_id]


def parent_successor(state: State, holding: Holding, terminals: tuple[str, ...]) -> str | None:
    """Follow an assigned parent link, even if a later relink closed it."""
    owners = state.resolve(holding.kn_id)
    if len(owners) == 1 and owners[0] in terminals:
        return owners[0]
    # A replacement link on the parent may have been assigned during the split.
    link = holding.event.payload
    assert isinstance(link, Link)
    owner = state.link_owner(link.record)
    return owner if owner in owners and owner in terminals else None


def fragment_successor(
    state: State, record_id: str, version_id: str, terminals: tuple[str, ...]
) -> str | None:
    """Place a fragment claim under one terminal successor for fact projection."""
    parent = fragment_parent(state, record_id, version_id)
    return None if parent is None else parent_successor(state, parent, terminals)
