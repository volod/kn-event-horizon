"""Compare scalar fields and complete set statements with their record's claim history."""

from collections.abc import Iterator

from kn.identity.model import Change, FieldChange, FieldHash, Version
from kn.identity.tracking.order import Observation
from kn.identity.tracking.slots import REMOVED, Baseline, Fields, Place, SlotKey, reading


def classify(known: Fields, version: Version, before: str | None = None) -> tuple[FieldChange, ...]:
    """The changes of one version, which stands right before an observation when it arrives late."""
    stated = {item.field_id: item for item in version.field_hashes}
    result: list[FieldChange] = []
    for field_id in sorted(known.slots.keys() | stated.keys()):
        item = stated.get(field_id)
        if item is None:
            result.extend(_not_stated(known, field_id))
        elif item.items is None:
            result.append(_scalar_change(known, item, version, before))
        else:
            result.extend(_set_changes(known, item, version, before))
    return tuple(result)


def confirmed(known: Fields, version: Version, event_id: str) -> tuple[FieldChange, ...]:
    """The claims that an observation repeats: those that hold at its place."""
    result: list[FieldChange] = []
    for item in version.field_hashes:
        keys = [None] if item.items is None else [member.item_key for member in item.items]
        for key in keys:
            stated = reading(version, (item.field_id, key))
            claim = known.at((item.field_id, key), event_id)
            if stated is not None and claim is not None and claim.digest == stated:
                result.append(_change((item.field_id, key), "unchanged", stated, stated))
    return tuple(result)


def outdated(item: FieldHash) -> FieldChange:
    return FieldChange(field_id=item.field_id, change="outdated", current_hash=item.digest)


def _not_stated(known: Fields, field_id: str) -> Iterator[FieldChange]:
    """The claims that a version leaves alone, because it says nothing about the field."""
    for key, claim in sorted(known.latest(field_id).items(), key=lambda entry: entry[0] or ""):
        if claim.digest != REMOVED:
            yield _change((field_id, key), "not_stated", claim.digest)


def _scalar_change(
    known: Fields, item: FieldHash, version: Version, before: str | None
) -> FieldChange:
    if item.field_id in known.sets and (
        before is None
        or any(_states_set(known, entry, item.field_id) for entry in known.split(before)[0])
    ):
        raise ValueError(f"the record already tracks {item.field_id} as a set")
    slot = (item.field_id, None)
    place = known.place(slot, before)
    empty = not version.holds(*slot)
    if empty and place.previous is None:
        return _change(slot, "not_stated")
    return _stated(slot, place, item.digest, empty=empty)


def _set_changes(
    known: Fields, item: FieldHash, version: Version, before: str | None
) -> list[FieldChange]:
    """The members that a set states or leaves out, and the single value that it replaces."""
    _, later = known.split(before)
    if any(
        known.states(entry, item.field_id) and not _states_set(known, entry, item.field_id)
        for entry in later
    ):
        # The newer version states one value, which does not say which members left the set.
        return [outdated(item)]
    keys = known.slots.get(item.field_id, {}).keys() | {
        entry.item_key for entry in item.items or ()
    }
    result: list[FieldChange] = []
    for key in sorted(keys, key=lambda entry: entry or ""):
        slot = (item.field_id, key)
        place = known.place(slot, before)
        stated = reading(version, slot)
        if stated is not None and stated != REMOVED:
            result.append(_stated(slot, place, stated))
        elif _leaves(place):
            assert place.previous is not None
            result.append(_change(slot, "removed", place.previous.digest, place=place))
    return result


def _states_set(known: Fields, entry: Observation, field_id: str) -> bool:
    stated = entry.version.stated(field_id)
    return stated is not None and stated.items is not None and known.states(entry, field_id)


def _leaves(place: Place) -> bool:
    """Whether a member that a set leaves out had a value there that no claim beside it removes."""
    held = place.previous is not None and place.previous.digest != REMOVED
    return held and place.repeated(REMOVED) is None


def _stated(slot: SlotKey, place: Place, current: str, *, empty: bool = False) -> FieldChange:
    if place.repeated(current) is not None:
        return _change(slot, "unchanged", current, current)
    before: Baseline | None = place.previous
    if before is None:
        return _change(slot, "added", None, current, place)
    return _change(slot, "emptied" if empty else "changed", before.digest, current, place)


def _change(
    slot: SlotKey,
    change: Change,
    previous: str | None = None,
    current: str | None = None,
    place: Place | None = None,
) -> FieldChange:
    repeats = () if place is None else place.repeats
    return FieldChange(
        field_id=slot[0],
        item_key=slot[1],
        change=change,
        previous_hash=previous,
        current_hash=current,
        restated_by=tuple(item.first.event_id for item in repeats),
    )
