"""Compare scalar fields and complete set statements with their record's claim history."""

from dataclasses import dataclass, field

from kn.identity.model import Change, FieldChange, FieldHash, SourceKey
from kn.identity.state import State
from kn.review.model import digest

# A removed member has no current reading hash. This baseline distinguishes its removal from
# any stated value so a later re-addition can supersede the removal, even with identical content.
_REMOVED = digest({"removed": True})
_CLAIMED = frozenset({"added", "changed", "emptied"})


@dataclass(frozen=True)
class Baseline:
    digest: str
    version_id: str


@dataclass
class Fields:
    slots: dict[str, dict[str | None, Baseline]] = field(default_factory=dict)
    sets: set[str] = field(default_factory=set)

    def previous(self, change: FieldChange) -> Baseline:
        return self.slots[change.field_id][change.item_key]

    def apply(self, change: FieldChange, version_id: str) -> None:
        if change.change == "removed":
            slots = self.slots.setdefault(change.field_id, {})
            if change.item_key is None:
                slots.pop(None, None)
            else:
                slots[change.item_key] = Baseline(_REMOVED, version_id)
        elif change.change in _CLAIMED and change.current_hash is not None:
            slots = self.slots.setdefault(change.field_id, {})
            slots[change.item_key] = Baseline(change.current_hash, version_id)


def baseline(state: State, record: SourceKey, at: int | None = None) -> Fields:
    """Latest claim hashes as of a journal position, including removals for re-additions."""
    known = Fields()
    for version_id in state.record_versions.get(record.record_id, ()):
        change_set = state.version_changes.get(version_id)
        if change_set is None or (at is not None and state.positions[change_set] >= at):
            continue
        version = state.versions[version_id]
        known.sets.update(item.field_id for item in version.field_hashes if item.items is not None)
        for item in state.changes[change_set].changes:
            known.apply(item, version_id)
    return known


def classify(
    known: Fields, hashes: tuple[FieldHash, ...], empty_scalars: set[str]
) -> tuple[FieldChange, ...]:
    stated = {item.field_id: item for item in hashes}
    result: list[FieldChange] = []
    for field_id in sorted(known.slots.keys() | stated.keys()):
        before = known.slots.get(field_id, {})
        item = stated.get(field_id)
        if field_id in known.sets or (item is not None and item.items is not None):
            result.extend(_set_changes(field_id, before, item))
        else:
            result.append(
                _scalar_change(field_id, before.get(None), item, field_id in empty_scalars)
            )
    return tuple(result)


def _scalar_change(
    field_id: str, known: Baseline | None, item: FieldHash | None, empty: bool
) -> FieldChange:
    previous = known.digest if known is not None else None
    if item is None or (empty and known is None):
        return FieldChange(field_id=field_id, change="not_stated", previous_hash=previous)
    return _stated(field_id, None, previous, item.digest, empty)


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
        previous = before.digest if before is not None else None
        if current is not None:
            result.append(_stated(field_id, item_key, previous, current))
        elif previous is not None and previous != _REMOVED:
            result.append(
                FieldChange(
                    field_id=field_id,
                    item_key=item_key,
                    change="not_stated" if item is None else "removed",
                    previous_hash=previous,
                )
            )
    return result


def _stated(
    field_id: str, item_key: str | None, previous: str | None, current: str, empty: bool = False
) -> FieldChange:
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
    )
