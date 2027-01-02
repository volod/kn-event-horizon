"""The object of a source record, also after its link was closed or the object has changed.

A retirement closes the links of an object and a restoration does not open them again, so the last
link still names the object. An object that no record is linked to keeps its anchoring record. Both
follow the redirects of a merge and a split.
"""

from collections.abc import Iterable

from kn.identity.matching.registry import anchor, is_active, source_links
from kn.identity.model import Retire, SourceKey
from kn.identity.state import Holding, State


def closed_by_retirement(state: State, link: Holding) -> bool:
    """Whether an ended link names an object that keeps its record. A person's unlink does not."""
    at = link.ended_sequence
    return at is not None and isinstance(state.events[at - 1].payload, Retire)


def record_owners(state: State, record: SourceKey) -> tuple[str, ...]:
    """The present objects of a record: several after a split, and none that a person unlinked."""
    links = source_links(state, record)
    if not links:
        kn_id = anchor(state, record)
    elif links[-1].ended_event is None or closed_by_retirement(state, links[-1]):
        kn_id = links[-1].kn_id
    else:
        kn_id = None
    return () if kn_id is None else state.resolve(kn_id)


def retired_object(state: State, record: SourceKey, before: int | None = None) -> str | None:
    """The object whose retirement closed the last link of a record, as of a journal position."""
    links = [
        link
        for link in source_links(state, record)
        if before is None or link.event.sequence < before
    ]
    if not links or not closed_by_retirement(state, links[-1]):
        return None
    if before is not None and links[-1].was_active(before):
        return None
    kn_id = links[-1].kn_id if before is None else links[-1].owner_before(before)
    found = state.resolve(kn_id, before)
    return found[0] if len(found) == 1 else kn_id


def takers(state: State, record: SourceKey) -> tuple[str, ...]:
    """The objects that accept a record, whatever classes they have."""
    return tuple(key for key in record_owners(state, record) if is_active(state, key))


def all_retired(state: State, owners: Iterable[str]) -> bool:
    """Whether a record has objects and every one is retired, so that they keep it out."""
    states = {state.objects[key].state for key in owners}
    return states == {"retired"}


def reopened(state: State, source: str) -> frozenset[SourceKey]:
    """The records that an object takes again and that their latest match left out."""
    latest = (state.matches[key] for key in state.record_matches.values())
    return frozenset(
        match.record
        for match in latest
        if match.record.source == source
        and match.decision == "left_out"
        and takers(state, match.record)
    )
