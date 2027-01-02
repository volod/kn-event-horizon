"""Keep a plan and its apply on the current identities of KN.

A plan names only active objects: values, references and observations of a merged or split object
belong to the object that holds them now. The classes of an object select its resources. Apply
refuses a plan that an identity change has overtaken, or whose evidence was withdrawn.
"""

from collections import defaultdict
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from itertools import batched
from pathlib import Path
from typing import Any

import sqlalchemy as sa

from kn.evidence.availability import TOMBSTONED, ClaimEvidenceStatus
from kn.evidence.model import Claim
from kn.evidence.store import evidence_tables
from kn.identity import store
from kn.identity.claim_placement import claim_owner
from kn.identity.journal import Journal as IdentityJournal
from kn.identity.state import State
from kn.interchange.export.model import ObjectSnapshot, Reading, Snapshot
from kn.interchange.export.query import read_snapshot
from kn.interchange.inventree.export.errors import ExportError
from kn.interchange.inventree.export.model import ExportPlan
from kn.interchange.inventree.export.roles import ROLE
from kn.interchange.inventree.moves import settle_bindings, waiting
from kn.interchange.ledger.model import LedgerRows
from kn.interchange.sync.fold import fold
from kn.interchange.sync.journal import Journal
from kn.interchange.sync.sent import SentValues, sent_values
from kn.keys.typed import KN_ID_FORM
from kn.review.fact_scope import applied
from kn.review.model import Decision

_ACTIVE = "active"
OVERTAKEN = "an identity change moved or reclassified an object of this plan; plan again"
WITHDRAWN = "evidence behind a value of this plan was withdrawn; plan again"
_LOOKUP_BATCH = 500


@dataclass(frozen=True, slots=True)
class Known:
    """What KN holds at one moment, by current KN IDs, and the ledger of the counterpart."""

    snapshot: Snapshot
    decisions: tuple[Decision, ...]
    rows: LedgerRows
    waiting: frozenset[str]
    last_writes: SentValues
    # The company roles that the imports of this counterpart have ever read, also withdrawn ones.
    stated_roles: Mapping[str, frozenset[str]]


def read_known(
    engine: sa.Engine, data_dir: Path, instance: str, audience: str, source_id: str
) -> Known:
    """Finish an interrupted identity change, then read everything under the identity lock."""
    with engine.begin() as connection:
        state = _settled(connection, data_dir)
        events = Journal(data_dir, instance).read()
        rows = fold(events)

        def owner(claim: Claim) -> str | None:
            return claim_owner(state, claim.kn_id, claim.record_id, claim.source_version_id)

        snapshot = current(read_snapshot(connection, audience, owner), state)
        decisions = applied(connection)
        roles = _stated_roles(connection, source_id, state)
        return Known(snapshot, decisions, rows, waiting(rows, state), sent_values(events), roles)


def _stated_roles(
    connection: sa.Connection, source_id: str, state: State
) -> dict[str, frozenset[str]]:
    """A role that the instance stated once and no longer holds is a flag that its owner removed."""
    claims = evidence_tables()[Claim.TABLE]
    query = (
        sa.select(claims.c.kn_id, claims.c.value_concept)
        .where(claims.c.source_id == source_id, claims.c.field_id == ROLE)
        .where(claims.c.value_concept.is_not(None))
        .distinct()
    )
    found: dict[str, set[str]] = defaultdict(set)
    for kn_id, role in connection.execute(query):
        for owner in state.resolve(str(kn_id)) if kn_id in state.objects else ():
            found[owner].add(str(role))
    return {kn_id: frozenset(roles) for kn_id, roles in found.items()}


def _settled(connection: sa.Connection, data_dir: Path) -> State:
    state = store.apply(connection, IdentityJournal(data_dir), lambda locked: locked.state)
    # An apply can bind an object at the moment in which a review merges it.
    settle_bindings(data_dir, state)
    return state


def current(snapshot: Snapshot, state: State) -> Snapshot:
    """Only active objects, with each reference to a changed object on its one successor."""
    active = {item.kn_id for item in snapshot.objects if item.state == _ACTIVE}
    return replace(
        snapshot,
        objects=tuple(_object(item, state) for item in snapshot.objects if item.kn_id in active),
        observations=tuple(
            replace(item, readings=_readings(item.readings, state))
            for item in snapshot.observations
            if item.subject_kn_id in active
        ),
    )


def _object(item: ObjectSnapshot, state: State) -> ObjectSnapshot:
    attributes = tuple(
        replace(
            entry,
            value={name: str(_resolved(value, state)) for name, value in entry.value.items()},
        )
        for entry in item.attributes
    )
    return replace(item, attributes=attributes, readings=_readings(item.readings, state))


def _readings(readings: tuple[Reading, ...], state: State) -> tuple[Reading, ...]:
    return tuple(replace(item, value=_resolved(item.value, state)) for item in readings)


def _resolved(value: Any, state: State) -> Any:
    if not isinstance(value, str) or value not in state.objects:
        return value
    owners = state.resolve(value)
    return owners[0] if len(owners) == 1 else value


class CurrentPlan:
    """Refuses to go on with a plan when an identity change has overtaken one of its objects."""

    def __init__(self, plan: ExportPlan, data_dir: Path) -> None:
        self._classes = plan.classes
        self._named = frozenset((*named(plan), *plan.classes))
        self._identity = IdentityJournal(data_dir)
        self._ledger = Journal(data_dir, plan.instance)
        self._seen: int | None = None

    def settle(self, engine: sa.Engine) -> None:
        """Finish an interrupted identity change before the first check."""
        with engine.begin() as connection:
            _settled(connection, self._identity.data_dir)

    def __call__(self) -> None:
        with self._identity.locked() as locked:
            state = locked.state
            if len(state.events) == self._seen:
                return
            self._seen = len(state.events)
            held = waiting(fold(self._ledger.read()), state)
            objects = state.objects
            for kn_id in self._named:
                if kn_id in held or kn_id not in objects or objects[kn_id].state != _ACTIVE:
                    raise ExportError("reference", OVERTAKEN)
            for kn_id, planned in self._classes.items():
                if state.classes.of(kn_id) != planned:
                    raise ExportError("reference", OVERTAKEN)


def require_evidence(engine: sa.Engine, plan: ExportPlan) -> None:
    """Refuse a plan when a claim behind its values is withdrawn or no longer stored."""
    status = evidence_tables()[ClaimEvidenceStatus.TABLE]
    with engine.begin() as connection:
        # A sweep holds the same lock, so this waits for one that has begun.
        store.lock(connection)
        for keys in batched(plan.claims, _LOOKUP_BATCH):
            query = (
                sa.select(sa.func.count())
                .select_from(status)
                .where(status.c.claim_key.in_(keys), status.c.status != TOMBSTONED)
            )
            if connection.scalar(query) != len(keys):
                raise ExportError("reference", WITHDRAWN)


def with_classes(plan: ExportPlan, snapshot: Snapshot) -> ExportPlan:
    """The plan with the classes that its objects had when it was made."""
    found: dict[str, list[str]] = defaultdict(list)
    for item in snapshot.objects:
        found[item.kn_id].append(item.class_id)
    names = sorted(set(named(plan)) & found.keys())
    return replace(plan, classes={kn_id: tuple(sorted(found[kn_id])) for kn_id in names})


def named(plan: ExportPlan) -> Iterator[str]:
    """Every KN ID of the plan: its objects, the references they send, and its conflicts."""
    for item in plan.objects:
        yield from _ids(item.kn_id)
        yield from (found for field in item.fields for found in _ids(field.after))
        yield from (found for value in item.wire.values() for found in _ids(value))
    for conflict in plan.conflicts:
        yield from _ids(conflict.kn_id)


def _ids(value: object) -> Iterator[str]:
    if isinstance(value, Mapping):
        value = value.get("kn_id")
    if isinstance(value, str) and KN_ID_FORM.accepts(value):
        yield value
