"""Compare scalar fields and complete set statements with their record's claim history."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Self

from kn.identity.model import Change, ChangeSet, FieldChange, FieldHash, SourceKey, Version
from kn.identity.state import State
from kn.identity.tracking.order import Ordered
from kn.review.model import digest

# A removed member has no current reading hash. This baseline distinguishes its removal from
# any stated value so a later re-addition can supersede the removal, even with identical content.
_REMOVED = digest({"removed": True})
_CLAIMED = frozenset({"added", "changed", "emptied", "removed"})


@dataclass(frozen=True)
class Baseline:
    """The latest claim of one field or set member, by its version and the change set that made it."""

    digest: str
    version_id: str
    change_set_id: str
    recorded_at: datetime
    # For an emptied claim, the claim that it supersedes.
    empties: Self | None = None


@dataclass
class Fields:
    slots: dict[str, dict[str | None, Baseline]] = field(default_factory=dict)
    sets: set[str] = field(default_factory=set)

    def previous(self, change: FieldChange) -> Baseline:
        return self.slots[change.field_id][change.item_key]

    def apply(self, change_set_id: str, made: ChangeSet, versions: Mapping[str, Version]) -> None:
        version = versions[made.version_id]
        outdated = {item.field_id for item in made.changes if item.change == "outdated"}
        stated = {item.field_id for item in version.field_hashes if item.items is not None}
        self.sets.update(stated - outdated)
        for change in made.changes:
            if change.change not in _CLAIMED:
                continue
            slots = self.slots.setdefault(change.field_id, {})
            before = slots.get(change.item_key)
            claim = _claimed(change_set_id, made.version_id, version.observed_at, change, before)
            if change.emptied_by is not None:
                claim = _emptied(claim, change, versions[change.emptied_by])
            # A set replaces the single value that the field had before.
            if claim.digest == _REMOVED and change.item_key is None:
                del slots[None]
            else:
                slots[change.item_key] = claim


def _claimed(
    change_set_id: str, version_id: str, at: datetime, change: FieldChange, before: Baseline | None
) -> Baseline:
    """The claim that a version makes for a field or set member after the claim `before` it."""
    if change.emptied_by is not None and before is not None:
        at = max(at, before.recorded_at)
    empties = before if change.change in {"emptied", "removed"} else None
    return Baseline(change.current_hash or _REMOVED, version_id, change_set_id, at, empties)


def _emptied(claim: Baseline, change: FieldChange, newer: Version) -> Baseline:
    """The claim of a newer version that empties a late value at once."""
    assert change.emptied_by is not None
    stated = newer.stated(change.field_id)
    return Baseline(
        _REMOVED if stated is None or stated.items is not None else stated.digest,
        change.emptied_by,
        claim.change_set_id,
        max(claim.recorded_at, newer.observed_at),
        claim,
    )


def baseline(state: State, record: SourceKey, at: int | None = None) -> Fields:
    """Latest claims as of a journal position, including removals for re-additions."""
    known = Fields()
    made = (
        state.version_changes.get(key) for key in state.record_versions.get(record.record_id, ())
    )
    # An interrupted version gets its change set after those of versions that arrived later.
    for key in sorted((key for key in made if key is not None), key=state.positions.__getitem__):
        if at is None or state.positions[key] < at:
            known.apply(key, state.changes[key], state.versions)
    return known


def classify(
    known: Fields, hashes: tuple[FieldHash, ...], empty_scalars: set[str], newer: Ordered = ()
) -> tuple[FieldChange, ...]:
    """The changes of one version, where `newer` versions of its record can have arrived before."""
    stated = {item.field_id: item for item in hashes}
    result: list[FieldChange] = []
    for field_id in sorted(known.slots.keys() | stated.keys()):
        before = known.slots.get(field_id, {})
        item = stated.get(field_id)
        later = [entry for entry in newer if item is not None and entry[1].stated(field_id)]
        if item is not None and later:
            result.extend(_late_changes(before, item, field_id in empty_scalars, later))
        elif field_id in known.sets or (item is not None and item.items is not None):
            result.extend(_set_changes(field_id, before, item))
        else:
            result.append(
                _scalar_change(field_id, before.get(None), item, field_id in empty_scalars)
            )
    return tuple(result)


def _late_changes(
    known: dict[str | None, Baseline], item: FieldHash, empty: bool, newer: Ordered
) -> list[FieldChange]:
    """A field that newer versions state too.

    A newer value makes the late one outdated. Where every newer version leaves the field or the set
    member empty, the late value is claimed, and the newest of them empties it. A record that kept to
    the order of its versions has the same current claim.
    """
    values: dict[str | None, str] = {} if empty else {None: item.digest}
    if item.items is not None:
        # A single value does not say which members left a set.
        single = any(
            (later := version.stated(item.field_id)) and later.items is None for _, version in newer
        )
        values = {} if single else {member.item_key: member.digest for member in item.items}
    claimed = [
        _stated(item.field_id, key, known.get(key), value, emptied_by=newer[-1][0])
        for key, value in values.items()
        if not any(version.holds(item.field_id, key) for _, version in newer)
    ]
    if claimed and item.items is None:
        return claimed
    outdated = FieldChange(field_id=item.field_id, change="outdated", current_hash=item.digest)
    return [outdated, *claimed]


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
    stated = {} if item is None else {member.item_key: member.digest for member in item.items or ()}
    result: list[FieldChange] = []
    for item_key in sorted(known.keys() | stated.keys(), key=lambda key: key or ""):
        current = stated.get(item_key) if item_key is not None else None
        before = known.get(item_key)
        if current is not None:
            result.append(_stated(field_id, item_key, before, current))
        elif before is not None and before.digest != _REMOVED:
            result.append(
                FieldChange(
                    field_id=field_id,
                    item_key=item_key,
                    change="not_stated" if item is None else "removed",
                    previous_hash=before.digest,
                )
            )
    return result


def _stated(
    field_id: str,
    item_key: str | None,
    known: Baseline | None,
    current: str,
    empty: bool = False,
    emptied_by: str | None = None,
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
    )
