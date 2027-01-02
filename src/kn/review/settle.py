"""Bring what depends on changed objects to the state that a rebuild gives, with the change itself."""

from collections.abc import Iterable
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.engine import Connection, RowMapping

from kn.contracts.registry import registered_contracts
from kn.domains.space.projection import project
from kn.evidence.read import lookup
from kn.evidence.store import evidence_tables
from kn.identity.claim_placement import chosen_later
from kn.identity.events import Event
from kn.identity.model import ClassStated, Link, Merge, Reclassify, Split, Unlink
from kn.identity.state import State
from kn.review.fact_scope import family
from kn.review.facts import refresh_from
from kn.review.tags import project_tags


def moved(state: State, events: Iterable[Event]) -> frozenset[str]:
    """The objects whose claims these events give to other objects."""
    found: set[str] = set()
    for event in events:
        if isinstance(event.payload, Merge | Split):
            found.add(event.payload.kn_id)
        elif isinstance(event.payload, Link):
            found |= chosen_later(state, event)
    return frozenset(found)


def settle_facts(connection: Connection, state: State, events: Iterable[Event]) -> None:
    """Select again every fact of the moved objects, and every fact that names one as its value.

    A merge and a split move claims, and so does a link that chooses the successor of a split. A
    retirement, a restoration and a reclassification move none, so they change no fact.
    """
    objects = moved(state, events)
    if not objects:
        return
    tables = evidence_tables()
    touched = _subjects(connection, tables["claims"], family(state, objects))
    if touched:
        refresh_from(
            connection, state, registered_contracts(), touched=touched, replace_history=True
        )
    # The tags that an import wrote itself have no claim.
    project_tags(connection, state, tables, objects)


def settle(connection: Connection, data_dir: Path, state: State, events: Iterable[Event]) -> None:
    """Settle the facts and the exchange bindings that the projected events moved."""
    found = tuple(events)
    settle_facts(connection, state, found)
    _settle_classes(connection, state, found)
    # An object that loses a class also loses the bindings of the class.
    if not any(isinstance(item.payload, Merge | Split | Reclassify | Unlink) for item in found):
        return
    from kn.interchange.inventree.moves import settle_bindings

    settle_bindings(data_dir, state)


def _settle_classes(connection: Connection, state: State, events: Iterable[Event]) -> None:
    """An object has typed rows only in the tables of its classes, whatever its facts are.

    A record that leaves an object can take a class with it that no other record states.
    """
    objects = {
        event.payload.kn_id
        for event in events
        if isinstance(event.payload, Reclassify | Unlink)
        or (isinstance(event.payload, ClassStated) and _is_new(state, event, event.payload))
    }
    if not objects:
        return
    tables = evidence_tables()
    touched = _subjects(connection, tables["claims"], family(state, objects))
    project(connection, state, tables, touched=touched, records=())


def _is_new(state: State, event: Event, stated: ClassStated) -> bool:
    """Whether no statement before this one gave the object its class."""
    return not any(
        item.entity_class == stated.entity_class and item.since < event.sequence
        for item in state.classes.held(stated.kn_id)
    )


def _subjects(
    connection: Connection, claims: sa.Table, related: frozenset[str]
) -> set[tuple[str, str]]:
    rows: list[RowMapping] = []
    for column in (claims.c.kn_id, claims.c.value_kn_id):
        rows.extend(lookup(connection, claims, column, related))
    return {(row["kn_id"], row["field_id"]) for row in rows}
