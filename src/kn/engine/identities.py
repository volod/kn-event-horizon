"""Identity attributes that name an object by the ID of another instance.

The named object gets its identity first, and then the identity that its ID describes. So a record of
another producer and a local record of one object hold the same value.
"""

from collections.abc import Iterable, Mapping, Sequence

from kn.engine.references import UnknownObject, stated_object
from kn.identity.events import Event
from kn.identity.matching.observe import Observation
from kn.identity.model import Attribute, Match
from kn.identity.profiles import Profile
from kn.identity.state import RecordKey, State, is_left_out, is_review, record_key

# An observation to resolve, and the archived record that is its evidence.
type Request = tuple[Profile, Observation, str]

# The object of a record that gets a new KN ID in this load. No stored attribute can hold it yet.
UNMINTED = "unminted"


def named_first[K](names: Mapping[K, Iterable[K]]) -> tuple[list[K], bool]:
    """The keys, each one after those that it names, and whether some of them name each other.

    Otherwise the order stays. The walk keeps its own stack, because a source decides its depth.
    """
    entered: set[K] = set()
    done: dict[K, None] = {}
    cyclic = False
    stack = list(names)[::-1]
    while stack:
        key = stack.pop()
        if key in done:
            continue
        if key in entered:
            # Everything that it names is done.
            done[key] = None
            continue
        entered.add(key)
        known = [name for name in names[key] if name in names]
        cyclic |= any(name in entered and name not in done for name in known)
        stack += [key, *(name for name in known if name not in entered)]
    return list(done), cyclic


def in_identity_order(requests: Sequence[Request]) -> list[Request]:
    """The requests, with those of a named object before the ones that name it."""
    by_record: dict[RecordKey, list[Request]] = {}
    names: dict[RecordKey, dict[RecordKey, None]] = {}
    for request in requests:
        key = record_key(request[1].record)
        by_record.setdefault(key, []).append(request)
        found = names.setdefault(key, {})
        for item in request[1].attributes:
            if item.named is not None:
                found[record_key(item.named)] = None
    if not any(names.values()):
        return list(requests)
    return [request for key in named_first(names)[0] for request in by_record[key]]


def with_named(
    state: State,
    profile: Profile,
    incoming: Observation,
    planned: Mapping[RecordKey, str] | None = None,
) -> Observation:
    """The observation with the object of this instance as the value of each name.

    A repeated or replayed observation names the object as of its decision. One that waits for a
    review is resolved again, so it names the present object. `planned` gives the objects of records
    that the same load resolves and that are not journaled yet.
    """
    if all(item.named is None for item in incoming.attributes):
        return incoming
    entry = _decided(state, incoming.fingerprint(profile.digest))
    before = None if entry is None else entry.sequence
    unresolved = _recorded_as_stated(state, entry)
    attributes = []
    for item in incoming.attributes:
        stated = item.source_value
        if item.named is not None and (item.field_id, stated) not in unresolved:
            kn_id = (planned or {}).get(record_key(item.named))
            kn_id = kn_id or stated_object(state, item.named, before)
            if kn_id is None and stated in state.objects:
                # A package of this instance, replayed after the instance ID has changed.
                kn_id = stated
            if kn_id is None:
                raise UnknownObject(f"{item.field_id} names an unknown object")
            item = item.model_copy(update={"value": kn_id, "stated": stated})
        attributes.append(item)
    return incoming.model_copy(update={"attributes": tuple(attributes)})


def _decided(state: State, request: str) -> Event | None:
    entry = state.requests.get(request)
    return None if entry is None or is_review(entry) or is_left_out(entry) else entry


def _recorded_as_stated(state: State, entry: Event | None) -> set[tuple[str, str]]:
    """The attributes that a decision recorded, for a decision made before names were resolved.

    Its journal keeps the ID of the source, and a replay repeats the journal.
    """
    if entry is None or not isinstance(match := entry.payload, Match):
        return set()
    effects = state.events[entry.sequence : entry.sequence + match.trace.followup_count]
    return {
        (item.payload.field_id, item.payload.original)
        for item in effects
        if isinstance(item.payload, Attribute)
    }
