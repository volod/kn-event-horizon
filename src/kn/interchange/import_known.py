"""Which fields of a package had a value or an empty statement before the package was imported.

An import does not deliver a field that is empty on first sight. A replay has to repeat that choice,
but it reads the finished journal, which also holds versions from later packages.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass

from kn.identity.state import State
from kn.identity.tracking.changes import delivery_position
from kn.identity.tracking.delivery import Delivery
from kn.interchange.import_model import PACKAGE_CODE

# A question about a delivery, given whether its package states any value at all.
type Known = Callable[[Delivery, bool], bool]


@dataclass(frozen=True)
class FirstSight:
    """What an import does with an empty statement."""

    # Whether the field's record had a version, so that the statement empties it.
    known: Known
    # Whether an unknown observation field is journaled as waiting for an earlier value.
    waits: Known


def at_import(state: State) -> FirstSight:
    """A live import sees the journal as it is."""
    return FirstSight(
        known=lambda delivery, _: delivery.record.record_id in state.record_versions,
        waits=lambda *_: True,
    )


def at_replay(state: State, record_id: str, fetch_id: str, code_sha256: str) -> FirstSight:
    """The field was delivered then, or its record had a version before the package recorded one.

    The journal does not name a package whose import stopped before its first version. The replay
    completes that import, so every earlier version counts. A package without any value can also be
    unnamed because all its fields were left out, and they are left out again.

    `code_sha256` is the import rule that the archived capture names. An import of the earlier rule
    left out what now waits, and so does its replay. Of any other import, a waiting statement that
    the journal does not hold is one that an interruption lost, and the replay records it.
    """
    records_waiting = code_sha256 != PACKAGE_CODE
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

    def waits(delivery: Delivery, _: bool) -> bool:
        return records_waiting or delivery_position(state, delivery) is not None

    return FirstSight(known, waits)
