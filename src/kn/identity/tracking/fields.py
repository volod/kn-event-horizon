"""Compare scalar fields and complete set statements with their record's claim history."""

from collections.abc import Collection, Mapping
from itertools import takewhile

from kn.identity.model import Change, FieldChange, FieldHash, Version
from kn.identity.tracking.order import Ordered
from kn.identity.tracking.slots import REMOVED, Baseline, Fields, Slot


def classify(
    known: Fields, hashes: tuple[FieldHash, ...], empty_scalars: set[str], newer: Ordered = ()
) -> tuple[FieldChange, ...]:
    """The changes of one version, where `newer` versions of its record can have arrived before."""
    stated = {item.field_id: item for item in hashes}
    result: list[FieldChange] = []
    for field_id in sorted(known.slots.keys() | stated.keys()):
        before = known.latest(field_id)
        item = stated.get(field_id)
        empty = field_id in empty_scalars
        later = [entry for entry in newer if item is not None and entry[1].stated(field_id)]
        if item is not None and later:
            result.extend(_late_changes(known.slots.get(field_id, {}), item, empty, later))
        elif field_id in known.sets or (item is not None and item.items is not None):
            result.extend(_set_changes(field_id, before, item))
        else:
            result.append(_scalar_change(field_id, before.get(None), item, empty))
    return tuple(result)


def confirmed(known: Fields, version_id: str, version: Version) -> tuple[FieldChange, ...]:
    """The claims that a further fetch of a version repeats: those that it made or confirmed."""
    result: list[FieldChange] = []
    for item in version.field_hashes:
        slots = known.slots.get(item.field_id, {})
        for key, value in _members(item).items():
            claim = slots[key].stated.get(version_id) if key in slots else None
            if claim is not None and claim.digest == value:
                result.append(_repeated(item.field_id, key, value, version_id))
    return tuple(result)


def _members(item: FieldHash) -> dict[str | None, str]:
    """The stated value hashes, by set member or under no key for a single value."""
    if item.items is None:
        return {None: item.digest}
    return {member.item_key: member.digest for member in item.items}


def _late_changes(
    known: Mapping[str | None, Slot], item: FieldHash, empty: bool, newer: Ordered
) -> list[FieldChange]:
    """A field that newer versions state too.

    The late statement belongs before the next newer one. It confirms a claim beside its place that
    states the same. Before a scheduled change it gets a claim, because it holds until that change
    starts. Newer versions that leave the field or the set member empty give it a claim that they
    empty. A record that kept to the order of its versions has the same current claims. Any other
    newer value makes the late one outdated.
    """
    members = _members(item)
    found = [
        _late_change(known.get(key, Slot()), (item.field_id, key), value, empty, newer)
        for key, value in members.items()
    ]
    changes = [change for change in found if change is not None]
    if item.items is not None:
        changes += _late_removals(known, item.field_id, members.keys(), newer)
    if members and None not in found:
        return changes
    outdated = FieldChange(field_id=item.field_id, change="outdated", current_hash=item.digest)
    return [outdated, *changes]


def _late_change(
    slot: Slot, place: tuple[str, str | None], value: str, empty: bool, newer: Ordered
) -> FieldChange | None:
    """The change of one late value or empty statement; none when a newer one outdates it."""
    next_id, following = newer[0]
    beside = slot.stated.get(next_id)
    before = None if beside is None else slot.before(beside)
    if value in {claim.digest for claim in (beside, before) if claim is not None}:
        return _repeated(*place, value, next_id)
    if beside is not None and following.schedules(*place):
        if empty and before is None:
            return None
        return _stated(*place, before, value, empty, compared_with=next_id)
    return None if empty else _emptied_late(slot, place, value, newer)


def _emptied_late(
    slot: Slot, place: tuple[str, str | None], value: str, newer: Ordered
) -> FieldChange | None:
    """A late value that the next versions leave empty, until a scheduled change if one follows."""
    emptying = list(takewhile(lambda entry: not entry[1].holds(*place), newer))
    if not emptying or any(_mixes_sets(version, place) for _, version in emptying):
        return None
    # The newest one that empties at once stands before any that does so later.
    at_once = [key for key, version in emptying if not version.schedules(*place)]
    emptied_by = at_once[-1] if at_once else emptying[-1][0]
    if len(emptying) == len(newer):
        return _stated(*place, slot.latest, value, emptied_by=emptied_by)
    next_id, following = newer[len(emptying)]
    beside = slot.stated.get(next_id)
    if beside is None or not following.schedules(*place):
        return None
    before = slot.before(beside)
    return _stated(*place, before, value, emptied_by=emptied_by, compared_with=next_id)


def _mixes_sets(version: Version, place: tuple[str, str | None]) -> bool:
    """A single value does not say which members left a set."""
    stated = version.stated(place[0])
    return place[1] is not None and stated is not None and stated.items is None


def _late_removals(
    known: Mapping[str | None, Slot], field_id: str, stated: Collection[str | None], newer: Ordered
) -> list[FieldChange]:
    """The members that a late set leaves out, and that a scheduled change adds again later."""
    next_id, following = newer[0]
    result: list[FieldChange] = []
    for key, slot in sorted(known.items(), key=lambda entry: entry[0] or ""):
        beside = slot.stated.get(next_id)
        if key in stated or beside is None or not following.schedules(field_id, key):
            continue
        before = slot.before(beside)
        if before is not None and before.digest != REMOVED:
            result.append(_removed(field_id, key, before, next_id))
    return result


def _scalar_change(
    field_id: str, known: Baseline | None, item: FieldHash | None, empty: bool
) -> FieldChange:
    if item is None or (empty and known is None):
        previous = known.digest if known is not None else None
        return FieldChange(field_id=field_id, change="not_stated", previous_hash=previous)
    return _stated(field_id, None, known, item.digest, empty)


def _set_changes(
    field_id: str, known: dict[str | None, Baseline], item: FieldHash | None
) -> list[FieldChange]:
    if item is not None and item.items is None:
        raise ValueError(f"the record already tracks {field_id} as a set")
    stated = {} if item is None else _members(item)
    result: list[FieldChange] = []
    for item_key in sorted(known.keys() | stated.keys(), key=lambda key: key or ""):
        current = stated.get(item_key) if item_key is not None else None
        before = known.get(item_key)
        if current is not None:
            result.append(_stated(field_id, item_key, before, current))
        elif before is not None and before.digest != REMOVED and item is not None:
            result.append(_removed(field_id, item_key, before))
        elif before is not None and before.digest != REMOVED:
            change = FieldChange(
                field_id=field_id,
                item_key=item_key,
                change="not_stated",
                previous_hash=before.digest,
            )
            result.append(change)
    return result


def _repeated(field_id: str, item_key: str | None, value: str, compared_with: str) -> FieldChange:
    return FieldChange(
        field_id=field_id,
        item_key=item_key,
        change="unchanged",
        previous_hash=value,
        current_hash=value,
        compared_with=compared_with,
    )


def _removed(
    field_id: str, item_key: str | None, known: Baseline, compared_with: str | None = None
) -> FieldChange:
    return FieldChange(
        field_id=field_id,
        item_key=item_key,
        change="removed",
        previous_hash=known.digest,
        compared_with=compared_with,
    )


def _stated(
    field_id: str,
    item_key: str | None,
    known: Baseline | None,
    current: str,
    empty: bool = False,
    *,
    emptied_by: str | None = None,
    compared_with: str | None = None,
) -> FieldChange:
    previous = known.digest if known is not None else None
    change: Change
    if previous is None:
        change = "added"
    elif previous == current:
        change = "unchanged"
    else:
        change = "emptied" if empty else "changed"
    return FieldChange(
        field_id=field_id,
        item_key=item_key,
        change=change,
        previous_hash=previous,
        current_hash=current,
        emptied_by=emptied_by,
        compared_with=compared_with,
    )
