"""What an import reads from the exchange ledger of its counterpart, and what it records there."""

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path

from kn.archive.model import Metadata
from kn.contracts.model import canonical
from kn.identity.model import SourceKey
from kn.interchange.inventree.capture import RIGHTS
from kn.interchange.inventree.imports.pages import ObjectKey
from kn.interchange.inventree.moves import moved, open_moves, returned
from kn.interchange.inventree.profiles import InventreeProfile
from kn.interchange.ledger.errors import LedgerError
from kn.interchange.ledger.model import (
    OBJECT_FIELD,
    Binding,
    Conflict,
    FieldOwner,
    Provenance,
)
from kn.interchange.ledger.refs import next_version
from kn.interchange.ledger.validate import problems
from kn.interchange.model import InterchangeContract
from kn.interchange.sync.errors import refuse
from kn.interchange.sync.fold import fold
from kn.interchange.sync.journal import Event, Journal
from kn.interchange.sync.sent import SentValues, sent_values

ACTIVE = "active"
CLOSED = "closed"
MISSING = "counterpart_missing"
DUPLICATE = "duplicate_binding"
REVIEW = "review"
SAME_OBJECT = "same_object"
COPIED_METADATA = "metadata_without_binding"


@dataclass(frozen=True, slots=True)
class Bound:
    """An object that this import matched to a KN ID, or a second one for the same KN ID."""

    resource: str
    class_id: str
    key: str
    kn_id: str
    record: SourceKey
    capture: Metadata


class LedgerView:
    """The current rows of one counterpart, indexed for an import."""

    def __init__(self, events: Sequence[Event]) -> None:
        self.events = events
        self.rows = rows = fold(events)
        self.active = {
            (row.resource, row.counterpart_key): row
            for row in rows.bindings
            if row.ended_at is None
        }
        self.by_object = {
            (row.resource, row.subject): row for row in self.active.values() if row.series == ""
        }
        # Objects that lost their binding to an identity change, and wait for this import.
        moves = open_moves(rows)
        self.waiting = {(row.resource, row.counterpart_key) for row in moves}
        # An object that no binding holds is loaded again, although nothing in InvenTree changed.
        self.unplaced = any(row.kind == REVIEW for row in moves)

    def bound_keys(self) -> dict[str, frozenset[str]]:
        """The objects whose absence matters: the bound ones and those that wait for an import."""
        found: dict[str, set[str]] = {}
        for resource, key in (*self.active, *self.waiting):
            found.setdefault(resource, set()).add(key)
        return {resource: frozenset(keys) for resource, keys in found.items()}

    def detailed(self, adapter: InventreeProfile) -> dict[str, frozenset[str]]:
        """The bound objects in whose metadata KN may have left a field, by resource."""
        kept = {(item.resource, name) for item in adapter.resources for name in item.metadata}
        found: dict[str, set[str]] = {}
        for resource, key, field_id in sent_values(self.events):
            if (resource, field_id) in kept and (resource, key) in self.active:
                found.setdefault(resource, set()).add(key)
        return {resource: frozenset(keys) for resource, keys in found.items()}

    def placed(self, until: datetime) -> dict[ObjectKey, list[Binding]]:
        """The bindings of each object that were made before an instant, the last one at the end."""
        found: dict[ObjectKey, list[Binding]] = {}
        for row in sorted(self.rows.bindings, key=lambda item: int(item.binding_version)):
            if row.bound_at < until:
                found.setdefault((row.resource, row.counterpart_key), []).append(row)
        return found

    def last_writes(self, until: datetime) -> SentValues:
        """What KN may have left in each field by an instant."""
        return sent_values(self.events, until)


@dataclass(slots=True)
class Changes:
    """The bindings and conflicts that one import adds."""

    bound: list[Bound] = field(default_factory=list)
    missing: list[Binding] = field(default_factory=list)
    duplicates: list[ObjectKey] = field(default_factory=list)


def view(data_dir: Path, instance_id: str) -> LedgerView:
    return LedgerView(Journal(data_dir, instance_id).read())


def check_owners(current: LedgerView, owners: Iterable[FieldOwner]) -> None:
    """One field keeps one owner. Refuse a profile that states another one before any request."""
    stored = {(row.resource, row.field_id): row for row in current.rows.owners}
    for row in owners:
        if stored.get((row.resource, row.field_id), row) != row:
            raise refuse("ownership", "keep the recorded owner of each field")


def record(
    data_dir: Path,
    instance_id: str,
    contract: InterchangeContract,
    owners: Iterable[FieldOwner],
    bound: Iterable[Bound],
    copies: Iterable[Bound],
    missing: dict[ObjectKey, Metadata],
    outside: Iterable[ObjectKey],
    shared: frozenset[str],
    at: datetime,
) -> Changes:
    """Append the import to the ledger in one batch, after the whole ledger validates with it.

    `copies` are objects whose metadata names a KN ID that their own binding does not prove.
    `outside` are listed objects that stand for no KN object, such as an internal part without a
    manufacturer part. Several objects of a resource in `shared` can stand for one KN object without
    a conflict.
    """
    with Journal(data_dir, instance_id).locked() as locked:
        current = LedgerView(locked.events)
        check_owners(current, owners)
        writer = _Writer(instance_id, current, shared, at)
        events: list[Event] = [
            ("owner", row) for row in owners if row not in set(current.rows.owners)
        ]
        for key, capture in sorted(missing.items()):
            events.extend(writer.lose(key, capture))
        for item in bound:
            events.extend(writer.bind(item))
        for item in copies:
            events.extend(writer.duplicate(item, COPIED_METADATA))
        for key in sorted(outside):
            events.extend(writer.settle(key, (REVIEW,)))
        if found := problems(fold([*locked.events, *events]), contract):
            raise LedgerError(tuple(found))
        locked.append(events)
        return writer.changes


class _Writer:
    def __init__(
        self, instance_id: str, current: LedgerView, shared: frozenset[str], at: datetime
    ) -> None:
        self.instance_id = instance_id
        self.active = dict(current.active)
        self.by_object = dict(current.by_object)
        self.rows = current.rows
        self.shared = shared
        self.at = at
        self.changes = Changes()

    def lose(self, key: ObjectKey, capture: Metadata) -> Iterator[Event]:
        """A bound object is gone. KN keeps its own object and reports the binding."""
        binding = self.active.pop(key, None)
        if binding is None:
            yield from self.settle(key)
            return
        if binding.series == "":
            self.by_object.pop((binding.resource, binding.subject), None)
        ended = replace(binding, status=MISSING, ended_at=self.at)
        self.changes.missing.append(ended)
        yield "binding", ended
        yield "conflict", self._conflict(MISSING, ended, None, MISSING, capture)

    def bind(self, item: Bound) -> Iterator[Event]:
        key = (item.resource, item.key)
        if key in self.active:
            return
        if (item.resource, item.kn_id) in self.by_object:
            yield from self.duplicate(item, SAME_OBJECT)
            return
        binding = self._binding(item, ACTIVE)
        self.active[key] = self.by_object[item.resource, item.kn_id] = binding
        self.changes.bound.append(item)
        yield "binding", binding
        # The parameters and prices that ended with the binding of their object.
        for move in open_moves(self.rows):
            if (move.resource, move.counterpart_key) == key:
                for ended in returned(self.rows, self.active.values(), move, item.kn_id):
                    again = moved(self.rows, ended, item.kn_id, self.at)
                    self.active[again.resource, again.counterpart_key] = again
                    yield "binding", again
        yield from self.settle(key)

    def settle(
        self, key: ObjectKey, kinds: tuple[str, ...] = (MISSING, DUPLICATE, REVIEW)
    ) -> Iterator[Event]:
        """An object is bound again, gone or outside KN, so nothing about its binding is open."""
        for kind in kinds:
            for row in self._open(kind, key):
                yield "conflict", replace(row, resolved_at=self.at)

    def duplicate(self, item: Bound, reason: str) -> Iterator[Event]:
        """A second object for a KN ID that is bound: a closed row, and one open conflict."""
        key = (item.resource, item.key)
        first = self.by_object.get((item.resource, item.kn_id))
        if item.resource in self.shared or first is None or key in self.active:
            return
        self.changes.duplicates.append(key)
        if any(self._open(DUPLICATE, key)):
            return
        closed = self._binding(item, CLOSED)
        yield "binding", closed
        yield "conflict", self._conflict(DUPLICATE, closed, first, reason, item.capture)

    def _open(self, kind: str, key: ObjectKey) -> list[Conflict]:
        return [
            row
            for row in self.rows.conflicts
            if (row.kind, row.resource, row.counterpart_key) == (kind, *key)
            and row.field_id == OBJECT_FIELD
            and row.resolved_at is None
        ]

    def _binding(self, item: Bound, status: str) -> Binding:
        return Binding(
            counterpart_id=self.instance_id,
            resource=item.resource,
            class_id=item.class_id,
            counterpart_key=item.key,
            kn_id=item.kn_id,
            binding_version=next_version(self.rows.bindings, item.resource, item.key),
            bound_at=self.at,
            status=status,
            redirect_state="none",
            redirect_kn_id=None,
            ended_at=None if status == ACTIVE else self.at,
            rights=RIGHTS,
            provenance=_provenance(item.record.record_id, item.capture),
        )

    def _conflict(
        self, kind: str, binding: Binding, other: Binding | None, reason: str, capture: Metadata
    ) -> Conflict:
        return Conflict(
            kind=kind,
            counterpart_id=self.instance_id,
            resource=binding.resource,
            class_id=binding.class_id,
            counterpart_key=binding.counterpart_key,
            field_id=OBJECT_FIELD,
            kn_id=binding.kn_id,
            binding_version=binding.binding_version,
            other_counterpart_key=None if other is None else other.counterpart_key,
            other_binding_version=None if other is None else other.binding_version,
            opened_at=self.at,
            resolved_at=None,
            plan_version=None,
            detail=canonical({"reason": reason}),
            rights=RIGHTS,
            provenance=_provenance(binding.provenance.claim_key, capture),
        )


def _provenance(record_id: str, capture: Metadata) -> Provenance:
    """The ledger cites the source record, whose claims are in the evidence schema."""
    return Provenance(
        claim_key=record_id,
        origin_uri=capture.origin_uri,
        fetched_at=capture.fetched_at,
        licence=RIGHTS,
        record_version=capture.payload_sha256,
    )
