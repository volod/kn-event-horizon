"""The declared order of one record's versions, whatever the order in which they arrive."""

import math
import re
from collections.abc import Sequence
from datetime import datetime

from kn.identity.model import SourceKey, Version
from kn.identity.state import State
from kn.identity.tracking.delivery import Ordering

_NUMERIC = re.compile(r"[0-9]+")

# Versions with their IDs, in their declared order.
type Ordered = Sequence[tuple[str, Version]]


def order(version: Version, ordering: Ordering) -> tuple[int | datetime, datetime, str]:
    """The declared order of one record's versions; versions that are equal here follow the journal.

    Version text orders only where the source declares an order for it. Under `fetch` ordering it is
    a name that KN gave, a fetch ID or a digest, and says nothing about order.
    """
    primary: int | datetime | None = version.observed_at
    if ordering == "version":
        primary = int(version.version) if _NUMERIC.fullmatch(version.version) else None
    elif ordering == "updated":
        primary = version.source_updated_at
    if primary is None:
        raise ValueError(f"record versions cannot be ordered by {ordering}")
    named = ordering == "fetch" or version.version == version.fetch_id
    stated = "" if named else version.version
    return primary, version.observed_at, stated


def current(
    state: State, record: SourceKey, ordering: Ordering, at: int | None = None
) -> str | None:
    """The record's latest version, as of a journal sequence when one is given.

    Of versions that the declared order leaves equal, the last one journaled is the latest.
    """
    versions = [
        key
        for key in state.record_versions.get(record.record_id, ())
        if at is None or state.positions[key] < at
    ]
    return max(
        versions,
        key=lambda key: (order(state.versions[key], ordering), state.positions[key]),
        default=None,
    )


def newer(
    state: State,
    version: Version,
    ordering: Ordering,
    position: float = math.inf,
    at: float = math.inf,
) -> Ordered:
    """The versions after this one, whose changes were recorded before `at`.

    `position` is the journal position of the version, which orders versions that are equal otherwise.
    A version without its change set has claimed nothing yet. Its retry compares it again.
    """
    places = {
        key: (order(state.versions[key], ordering), float(state.positions[key]))
        for key in state.record_versions.get(version.record.record_id, ())
        if (made := state.version_changes.get(key)) is not None and state.positions[made] < at
    }
    place = (order(version, ordering), position)
    found = sorted((key for key in places if places[key] > place), key=places.__getitem__)
    return [(key, state.versions[key]) for key in found]
