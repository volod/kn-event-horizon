"""Let a kept import state again what a withdrawn one stated, although later imports were loaded.

The exchange ledger takes imports in the order of their captures, so such an import cannot be loaded. Its
objects have their KN IDs and bindings already. Only its observations are added, each at its place in the
history of its record. The withdrawn claims there then stand with the evidence of this import.
"""

from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence

from kn.archive import Archive
from kn.contracts.model import Contract
from kn.engine.claim_withdrawals import Withdrawn
from kn.engine.loader import track_all
from kn.engine.replay_order import REPEAT_ACTOR
from kn.identity.journal import Journal
from kn.identity.model import ChangeSet, Seen, Version
from kn.identity.profiles import load_profiles
from kn.identity.state import State
from kn.identity.tracking.delivery import Delivery
from kn.interchange.inventree.imports import ledger
from kn.interchange.inventree.imports.batch import Collected
from kn.interchange.inventree.imports.gaps import object_key
from kn.interchange.inventree.imports.identify import (
    Claimant,
    Resolved,
    Resolver,
    observation_of,
)
from kn.interchange.inventree.imports.load import Import
from kn.interchange.record_parts import METADATA_PART

# The version that a record had, by the key of the record.
type Wanted = Mapping[str, str]
_UNLINKED = "object_unlinked"


class RecordedResolver(Resolver):
    """Gives each record the object that it had at a journal position, and decides nothing."""

    def resolve(self, claimant: Claimant) -> Resolved | str:
        kn_id = self.state().link_owner(claimant.record, self.before)
        if kn_id is None:
            return _UNLINKED
        return Resolved(kn_id, claimant.class_id, claimant.record, observation_of(claimant))


def repeats(item: Import, wanted: Wanted) -> list[Delivery]:
    """The observations of the import that state the content of these versions."""
    journal = Journal(item.data_dir)
    state = journal.state()
    current = ledger.view(item.data_dir, item.source.instance_id)
    profiles = load_profiles(item.root)
    found: list[Delivery] = []
    for before, versions in _by_load(state, _listed(item.collected, wanted)).items():
        # What a value refers to can have been merged since, so the import is read as of that load.
        resolver = RecordedResolver(item.connection, journal, profiles, current, before)
        for mapped in item.map(resolver, settled=False).records:
            delivery = mapped.delivery
            version = state.versions.get(versions.get(delivery.record.key, ""))
            if version is not None and version.content_digest == delivery.content_digest:
                found.append(delivery)
    return found


def state_again(
    item: Import,
    archive: Archive,
    contracts: Sequence[Contract],
    deliveries: Sequence[Delivery],
    *,
    restoring: bool,
) -> int:
    """Add the observations. The import gets no entry in the exchange ledger and no checkpoint."""
    withdrawals = Withdrawn(archive, "as_recorded" if restoring else "as_withheld")
    journal = Journal(item.data_dir)
    stated, _ = track_all(
        item.connection, journal, deliveries, contracts, REPEAT_ACTOR, withdrawals
    )
    return stated


def recorded_repeats(state: State, collected: Collected) -> Wanted:
    """What a sweep let this import state again. Nothing when a run loaded the import."""
    fetches = collected.fetches()
    found: dict[str, str] = {}
    for (version_id, fetch_id), at in state.sightings.items():
        if fetch_id in fetches:
            if state.events[at - 1].actor != REPEAT_ACTOR:
                return {}
            found[state.versions[version_id].record.key] = version_id
    if found and any(item.fetch_id in fetches for item in state.versions.values()):
        return {}
    return found


def has_object(state: State, delivery: Delivery) -> bool:
    """Whether the record still has its object. One that a person retired stays out."""
    if state.link_owner(delivery.record) is not None:
        return True
    return delivery.parent is not None and state.record_link(delivery.parent) is not None


def _listed(collected: Collected, wanted: Wanted) -> Wanted:
    """The records whose object the import names, before anything is matched."""
    items = {f"{name}:{key}" for name, found in collected.items.items() for key in found}
    carried = {f"{name}:{key}" for name, key in collected.carried}
    return {
        key: version_id
        for key, version_id in wanted.items()
        if object_key(key) in (carried if key.endswith(METADATA_PART) else items)
    }


def _by_load(state: State, wanted: Wanted) -> dict[int, dict[str, str]]:
    """The versions by the journal position after the load that recorded them."""
    found: dict[int, dict[str, str]] = defaultdict(dict)
    end = 0
    for position, key, version_id in sorted(_positions(state, wanted)):
        if position >= end:
            end = _end_of_load(state, position)
        found[end][key] = version_id
    return found


def _positions(state: State, wanted: Wanted) -> Iterator[tuple[int, str, str]]:
    for key, version_id in wanted.items():
        yield state.positions[version_id], key, version_id


def _end_of_load(state: State, position: int) -> int:
    """A load decides its identities first, so what it tracked is one block of the journal."""
    actor, at = state.events[position - 1].actor, position
    while at < len(state.events):
        event = state.events[at]
        if event.actor != actor or not isinstance(event.payload, Version | Seen | ChangeSet):
            break
        at += 1
    return at + 1
