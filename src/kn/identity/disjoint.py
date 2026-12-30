"""Keep an object from having two entity classes that the ontology declares disjoint.

Only a write asks: replay accepts what the journal holds, so a later ontology row changes no history.
"""

from collections.abc import Iterable
from itertools import combinations

from kn.identity.model import Merge, Reclassify, Split
from kn.identity.state import Holding, State
from kn.semantic.disjoint import disjoint_pairs


def excluded(state: State, kn_id: str, entity_class: str) -> bool:
    """Whether an object that lacks a class cannot get it."""
    held = state.classes.of(kn_id)
    return entity_class not in held and any(
        frozenset({entity_class, item}) in disjoint_pairs() for item in held
    )


def require_compatible(state: State, change: object) -> None:
    """Refuse a change that would give one object two disjoint classes."""
    if isinstance(change, Merge):
        _require(state, (*state.classes.of(change.kn_id), *state.classes.of(change.survivor)))
    elif isinstance(change, Reclassify) and change.added is not None:
        kept = (item for item in state.classes.of(change.kn_id) if item != change.ended)
        _require(state, (change.added, *kept))
    elif isinstance(change, Split):
        for successor in change.successors:
            links = [
                state.holdings[item.item_id]
                for item in change.assignments
                if item.successor == successor and item.item_id in state.holdings
            ]
            _require(state, (*state.classes.of(successor), *_of_links(state, change.kn_id, links)))


def _of_links(state: State, kn_id: str, links: Iterable[Holding]) -> Iterable[str]:
    for holding in links:
        record = getattr(holding.event.payload, "record", None)
        if record is not None and holding.event.payload.kind == "linked":
            yield from (item.entity_class for item in state.classes.stated(record, kn_id))


def _require(state: State, classes: Iterable[str]) -> None:
    for first, second in combinations(sorted(set(classes)), 2):
        if frozenset({first, second}) in disjoint_pairs():
            raise ValueError(f"one object cannot have the disjoint classes {first} and {second}")
