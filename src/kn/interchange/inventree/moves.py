"""Give each exchange binding to the KN object that holds its counterpart after an identity change.

The binding of a merged object goes to the survivor. When the survivor is bound to another object of
the same resource, the earlier binding ends and one conflict stays open until the owner removes one
of the two in InvenTree. A binding that no successor can take is closed, with a conflict that the
next import settles. The moves follow from the identity state and the ledger alone, so repeating
them after an interruption appends only what is missing.
"""

import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path

from kn.contracts.model import canonical
from kn.identity.model import Link
from kn.identity.state import State
from kn.interchange.inventree.imports.scope import SHARED
from kn.interchange.ledger.model import OBJECT_FIELD, Binding, Conflict, LedgerRows
from kn.interchange.ledger.refs import next_version
from kn.interchange.sync.fold import fold
from kn.interchange.sync.journal import Event, exchange_journals

MERGED = "merged"
SPLIT = "split"
RECLASSIFIED = "reclassified"
MOVES = frozenset({MERGED, SPLIT, RECLASSIFIED})


def open_moves(rows: LedgerRows) -> tuple[Conflict, ...]:
    """The conflicts of identity changes that wait for the owner or for an import."""
    return tuple(
        row
        for row in rows.conflicts
        if row.resolved_at is None
        and row.field_id == OBJECT_FIELD
        and json.loads(row.detail).get("reason") in MOVES
    )


def waiting(rows: LedgerRows, state: State) -> frozenset[str]:
    """The current objects of the open moves. KN writes nothing about them."""
    return frozenset(
        owner
        for row in open_moves(rows)
        if row.kn_id in state.objects
        for owner in state.resolve(row.kn_id)
    )


def settle_bindings(data_dir: Path, state: State) -> int:
    """Append the moves that each counterpart ledger still lacks, and return their number."""
    added = 0
    for journal in exchange_journals(data_dir):
        with journal.locked() as locked:
            moves = _Moves(state, fold(locked.events), journal.counterpart_id)
            added += locked.append(list(moves.events()))
    return added


@dataclass(slots=True)
class _Moves:
    state: State
    rows: LedgerRows
    instance: str
    active: dict[tuple[str, str, str], Binding] = field(init=False)
    # Merged pairs of an ended and a kept object, whose dependent bindings do not move.
    paired: set[tuple[str, str]] = field(default_factory=set)

    def __post_init__(self) -> None:
        self.active = {
            (row.resource, row.kn_id, row.series): row
            for row in self.rows.bindings
            if row.ended_at is None and row.kn_id is not None
        }

    def events(self) -> Iterator[Event]:
        # An object comes before the parameters and prices that are bound for it.
        for key in sorted(self.active, key=lambda item: (item[2] != "", item)):
            binding, kn_id = self.active[key], key[1]
            if kn_id not in self.state.objects:
                continue
            owners = self.state.resolve(kn_id)
            if owners != (kn_id,):
                yield from self._move(binding, kn_id, owners)

    def _move(self, binding: Binding, kn_id: str, owners: tuple[str, ...]) -> Iterator[Event]:
        at = max(self._changed_at(kn_id), binding.bound_at)
        owner = self._owner(binding, owners)
        objects = self.state.objects
        if owner is None or objects[owner].entity_class != objects[kn_id].entity_class:
            closed = replace(binding, status="closed", ended_at=at)
            yield "binding", closed
            reason = SPLIT if owner is None else RECLASSIFIED
            yield "conflict", _conflict("review", closed, None, reason, at)
            return
        ended = replace(
            binding,
            status="redirected",
            redirect_state="redirect",
            redirect_kn_id=owner,
            ended_at=at,
        )
        yield "binding", ended
        key = (binding.resource, owner, binding.series)
        kept = self.active.get(key)
        if kept is None and (binding.series == "" or (kn_id, owner) not in self.paired):
            self.active[key] = moved(self.rows, ended, owner, at)
            yield "binding", self.active[key]
        elif kept is not None and binding.series == "" and binding.resource not in SHARED:
            self.paired.add((kn_id, owner))
            yield "conflict", _conflict("duplicate_binding", ended, kept, MERGED, at)

    def _owner(self, binding: Binding, owners: tuple[str, ...]) -> str | None:
        """The only successor, or the one that a split gave the record of this counterpart object."""
        if len(owners) == 1:
            return owners[0]
        key = f"{binding.resource}:{binding.counterpart_key}"
        for owner in owners:
            for holding in self.state.owned(owner).values():
                link = holding.event.payload
                if isinstance(link, Link) and self._names(link, key):
                    return owner
        return None

    def _names(self, link: Link, key: str) -> bool:
        """Whether a link is of this instance's record. A source ID is a domain and the instance."""
        return link.record.key == key and link.record.source.partition(":")[2] == self.instance

    def _changed_at(self, kn_id: str) -> datetime:
        # The change is one of the last events, so the search starts at the end.
        revision = self.state.objects[kn_id].revision_event
        return next(
            event.occurred_at for event in reversed(self.state.events) if event.event_id == revision
        )


def moved(rows: LedgerRows, ended: Binding, owner: str, at: datetime) -> Binding:
    """The next binding of a counterpart object, for the object that now holds it."""
    return replace(
        ended,
        kn_id=owner,
        binding_version=next_version(rows.bindings, ended.resource, ended.counterpart_key),
        bound_at=at,
        status="active",
        redirect_state="none",
        redirect_kn_id=None,
        ended_at=None,
    )


def returned(
    rows: LedgerRows, active: Iterable[Binding], settled: Conflict, owner: str
) -> tuple[Binding, ...]:
    """The parameter and price bindings that a merge ended with an object that is bound again."""
    current = tuple(active)
    objects = {(row.resource, row.counterpart_key) for row in current}
    series = {(row.resource, row.kn_id, row.series) for row in current}
    return tuple(
        row
        for row in rows.bindings
        if row.series != ""
        and (row.kn_id, row.status) == (settled.kn_id, "redirected")
        and (row.resource, row.counterpart_key) not in objects
        and (row.resource, owner, row.series) not in series
    )


def _conflict(
    kind: str, binding: Binding, other: Binding | None, reason: str, at: datetime
) -> Conflict:
    assert binding.kn_id is not None
    return Conflict(
        kind=kind,
        counterpart_id=binding.counterpart_id,
        resource=binding.resource,
        class_id=binding.class_id,
        counterpart_key=binding.counterpart_key,
        field_id=OBJECT_FIELD,
        kn_id=binding.kn_id,
        binding_version=binding.binding_version,
        other_counterpart_key=None if other is None else other.counterpart_key,
        other_binding_version=None if other is None else other.binding_version,
        opened_at=at,
        resolved_at=None,
        plan_version=None,
        detail=canonical({"reason": reason}),
        rights=binding.rights,
        provenance=binding.provenance,
    )
