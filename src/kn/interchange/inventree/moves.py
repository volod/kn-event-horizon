"""Give each exchange binding to the KN object that holds its counterpart after an identity change.

The binding of a merged object goes to the survivor. When the survivor is bound to another object of
the same resource, the earlier binding ends and one conflict stays open until the owner removes one
of the two in InvenTree. A binding that no successor can take is closed, with a conflict that the
next import settles, and so is the binding of a class that its object no longer has. The moves follow
from the identity state and the ledger alone, so repeating them after an interruption appends only
what is missing.
"""

import json
from collections import defaultdict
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
from kn.interchange.load import load
from kn.interchange.model import InterchangeContract
from kn.interchange.sync.fold import fold
from kn.interchange.sync.journal import Event, exchange_journals
from kn.quality.project_root import discover_project_root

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
    contract = load(discover_project_root())
    for journal in exchange_journals(data_dir):
        with journal.locked() as locked:
            moves = _Moves(state, fold(locked.events), journal.counterpart_id, contract)
            added += locked.append(list(moves.events()))
    return added


@dataclass(slots=True)
class _Moves:
    state: State
    rows: LedgerRows
    instance: str
    contract: InterchangeContract
    active: dict[tuple[str, str, str], Binding] = field(init=False)
    # Merged pairs of an ended and a kept object, whose dependent bindings do not move.
    paired: set[tuple[str, str]] = field(default_factory=set)
    # The classes of the object bindings that this pass closed, by KN ID.
    given_up: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    # The classes of the object bindings that this pass moved, by KN ID and successor.
    taken: dict[str, dict[str, set[str]]] = field(default_factory=lambda: defaultdict(dict))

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
            elif self._lost(binding, kn_id):
                yield from self._close(binding, kn_id, RECLASSIFIED)

    def _lost(self, binding: Binding, kn_id: str) -> bool:
        """Whether the object no longer has the class that a binding stands for."""
        if binding.series == "":
            return not self.state.classes.has(kn_id, binding.class_id)
        # A parameter or a price goes with the object that it belongs to in InvenTree.
        subjects = self.contract.classes_by_id[binding.class_id].subject_classes
        return not self.given_up[kn_id].isdisjoint(subjects)

    def _close(self, binding: Binding, kn_id: str, reason: str) -> Iterator[Event]:
        """End a binding. One conflict of the object stands for its parameters and prices too."""
        closed = replace(binding, status="closed", ended_at=self._closes_at(binding, kn_id))
        yield "binding", closed
        if binding.series == "":
            self.given_up[kn_id].add(binding.class_id)
        if binding.series == "" or not self.given_up[kn_id]:
            assert closed.ended_at is not None
            yield "conflict", _conflict("review", closed, None, reason, closed.ended_at)

    def _closes_at(self, binding: Binding, kn_id: str) -> datetime:
        return max(self._changed_at(kn_id), binding.bound_at)

    def _move(self, binding: Binding, kn_id: str, owners: tuple[str, ...]) -> Iterator[Event]:
        at = self._closes_at(binding, kn_id)
        owner = self._owner(binding, owners)
        if owner is None or (
            binding.series == "" and not self.state.classes.has(owner, binding.class_id)
        ):
            yield from self._close(binding, kn_id, SPLIT if owner is None else RECLASSIFIED)
            return
        ended = replace(
            binding,
            status="redirected",
            redirect_state="redirect",
            redirect_kn_id=owner,
            ended_at=at,
        )
        yield "binding", ended
        if binding.series == "":
            self.taken[kn_id].setdefault(owner, set()).add(binding.class_id)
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
        return self._parent_owner(binding)

    def _parent_owner(self, binding: Binding) -> str | None:
        """The one successor that got an object to which a parameter or a price can belong.

        KN wrote it, so it has no record of its own that a split could give to a successor.
        """
        if binding.series == "" or binding.kn_id is None:
            return None
        subjects = self.contract.classes_by_id[binding.class_id].subject_classes
        found = [
            owner
            for owner, classes in self.taken[binding.kn_id].items()
            if not classes.isdisjoint(subjects)
        ]
        return found[0] if len(found) == 1 else None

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
    """The parameter and price bindings that ended with an object that is bound again.

    A merge redirected them, or the class of the object ended together with its own binding.
    """
    current = tuple(active)
    objects = {(row.resource, row.counterpart_key) for row in current}
    series = {(row.resource, row.kn_id, row.series) for row in current}
    return tuple(
        row
        for row in rows.bindings
        if row.series != ""
        and row.kn_id == settled.kn_id
        and (
            row.status == "redirected"
            or (row.kn_id == owner and (row.status, row.ended_at) == ("closed", settled.opened_at))
        )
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
