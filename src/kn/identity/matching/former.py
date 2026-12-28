"""The object of a source record, also after its link was closed or the object has changed.

A retirement closes the links of an object and a restoration does not open them again, so the last
link still names the object. An object that no record is linked to keeps its anchoring record. Both
follow the redirects of a merge, a split and a reclassification.
"""

from collections.abc import Iterable

from kn.identity.matching.registry import anchor, is_active, source_links
from kn.identity.model import MatchRoute, Retire, SourceKey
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


def takers(state: State, record: SourceKey, entity_class: str) -> tuple[str, ...]:
    """The objects of a record that accept it as a record of this class."""
    owners = record_owners(state, record)
    return tuple(key for key in owners if is_active(state, entity_class, key))


def left_out(state: State, owners: Iterable[str], entity_class: str) -> MatchRoute | None:
    """Why the objects of a record keep it out, when an identity change and not the source did it."""
    found = [state.objects[key] for key in owners]
    if not found or any(is_active(state, entity_class, item.kn_id) for item in found):
        return None
    if all(item.state == "retired" for item in found):
        return "retired"
    earlier = {key for item in found for key in state.redirect_sources.get(item.kn_id, ())}
    if any(state.objects[key].entity_class == entity_class for key in earlier):
        return "reclassified"
    return None


def reopened(state: State, source: str) -> bool:
    """Whether an object takes a record of this source again that its latest match left out."""
    latest = (state.matches[key] for key in state.record_matches.values())
    return any(
        match.record.source == source and bool(takers(state, match.record, match.stated_class))
        for match in latest
        if match.stated_class is not None
    )
