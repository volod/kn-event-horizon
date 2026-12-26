"""Which fields of a package had a value or an empty statement before the package was imported.

An import leaves out a field that is empty on first sight. A replay has to repeat that choice, but it
reads the finished journal, which also holds versions from later packages.
"""

import math
from collections.abc import Callable

from kn.identity.state import State
from kn.identity.tracking.changes import delivery_position
from kn.identity.tracking.delivery import Delivery

# Whether a field's record was known, given whether its package states any value at all.
type Known = Callable[[Delivery, bool], bool]


def at_import(state: State) -> Known:
    """A live import sees the journal as it is."""
    return lambda delivery, _: delivery.record.record_id in state.record_versions


def at_replay(state: State, record_id: str, fetch_id: str) -> Known:
    """The field was delivered then, or its record had a version before the package recorded one.

    The journal does not name a package whose import stopped before its first version. The replay
    completes that import, so every earlier version counts. A package without any value can also be
    unnamed because all its fields were left out, and they are left out again.
    """
    recorded = [
        state.positions[key]
        for key, version in state.versions.items()
        if version.archive_record_id == record_id
    ]
    recorded += [position for (_, seen), position in state.sightings.items() if seen == fetch_id]
    first = min(recorded, default=None)

    def known(delivery: Delivery, states_values: bool) -> bool:
        if delivery_position(state, delivery) is not None:
            return True
        before = first if first is not None else (math.inf if states_values else 0)
        versions = state.record_versions.get(delivery.record.record_id, ())
        return any(state.positions[key] < before for key in versions)

    return known
