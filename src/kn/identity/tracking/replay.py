"""Validate source version, change set and sighting events during identity replay."""

from typing import TYPE_CHECKING

from kn.identity.events import Event
from kn.identity.model import ChangeSet, FieldChange, FieldHash, Link, Seen, SourceKey, Version

if TYPE_CHECKING:
    from kn.identity.state import State


def record_change_set(state: "State", payload: ChangeSet, event: Event) -> None:
    version = state.versions.get(payload.version_id)
    if version is None:
        raise ValueError("change set requires a known source version")
    if payload.version_id in state.version_changes:
        raise ValueError("source version already has a change set")
    if len({item.slot for item in payload.changes}) != len(payload.changes):
        raise ValueError("duplicate field changes")
    hashes = {item.field_id: item for item in version.field_hashes}
    members: dict[tuple[str, str | None], str] = {
        (item.field_id, member.item_key): member.digest
        for item in version.field_hashes
        for member in item.items or ()
    }
    for change in payload.changes:
        _validate_change(change, hashes.get(change.field_id), members.get(change.slot))
        if change.emptied_by is not None:
            _validate_emptying(state, version, change)
        if change.compared_with is not None:
            _validate_place(state, version, change)
    _validate_members(payload, set(members))
    state.changes[event.event_id] = payload
    state.version_changes[payload.version_id] = event.event_id
    state.positions[event.event_id] = event.sequence


def _validate_members(payload: ChangeSet, members: set[tuple[str, str | None]]) -> None:
    changed = {item.slot for item in payload.changes}
    outdated = {item.field_id for item in payload.changes if item.change == "outdated"}
    if any(field_id not in outdated for field_id, _ in members - changed):
        raise ValueError("change set must account for every stated set item")


def _validate_change(change: FieldChange, field: FieldHash | None, member_hash: str | None) -> None:
    if change.change == "outdated":
        _validate_outdated(change, field)
        return
    is_set = field is not None and field.items is not None
    if change.change == "removed":
        if not is_set or member_hash is not None:
            raise ValueError("removing an item requires a stated set without that item")
        return
    scalar_hash = None if field is None or is_set else field.digest
    if change.item_key is not None and (
        change.change == "emptied" or (change.change == "not_stated" and field is not None)
    ):
        raise ValueError("set item changes must reflect the stated membership")
    expected = scalar_hash if change.item_key is None else member_hash
    if change.current_hash is not None and change.current_hash != expected:
        raise ValueError("change set hashes must equal its version's field hashes")


def _validate_outdated(change: FieldChange, field: FieldHash | None) -> None:
    if field is None or change.item_key is not None or change.current_hash != field.digest:
        raise ValueError("an outdated change names a stated field with its hash")


def _validate_emptying(state: "State", version: Version, change: FieldChange) -> None:
    """A late value is emptied by another version of its record that leaves the field empty."""
    newer = state.versions.get(change.emptied_by or "")
    if (
        newer is None
        or change.emptied_by not in state.version_changes
        or newer.record != version.record
        or newer.stated(change.field_id) is None
        or newer.holds(change.field_id, change.item_key)
    ):
        raise ValueError("a late value requires a tracked version that leaves the field empty")


def _validate_place(state: "State", version: Version, change: FieldChange) -> None:
    """A late change repeats a claim beside its place, or comes before one that starts later."""
    newer_id = change.compared_with or ""
    newer = state.versions.get(newer_id)
    if (
        newer is None
        or newer.record != version.record
        or newer.stated(change.field_id) is None
        or not _has_claim(state, newer_id, change.slot)
    ):
        raise ValueError("a late change requires a tracked version with a claim for the field")
    if change.change != "unchanged" and not newer.schedules(*change.slot):
        raise ValueError("a late claim comes only before a scheduled change")


def _has_claim(state: "State", version_id: str, slot: tuple[str, str | None]) -> bool:
    """Whether a version made or confirmed a claim, or a late one was claimed for it to empty."""
    record = state.versions[version_id].record.record_id
    made = [state.version_changes.get(key) for key in state.record_versions[record]]
    return any(
        change.slot == slot
        and change.change not in {"not_stated", "outdated"}
        and version_id in {state.changes[key].version_id, change.emptied_by}
        for key in made
        if key is not None
        for change in state.changes[key].changes
    )


def record_sighting(state: "State", payload: Seen, event: Event) -> None:
    version = state.versions.get(payload.version_id)
    if version is None:
        raise ValueError("a sighting requires a known source version")
    sighting = (payload.version_id, payload.fetch_id)
    if payload.fetch_id == version.fetch_id or sighting in state.sightings:
        raise ValueError("source version was already seen in this fetch")
    state.sightings[sighting] = event.sequence
    state.saw(version.record, payload.observed_at)


def record_version(state: "State", payload: Version, event: Event) -> None:
    version_key = (payload.record.source, payload.record.key, payload.version)
    if version_key in state.version_keys:
        raise ValueError("source record version already exists")
    if payload.parent_link_id is not None:
        _validate_parent_link(state, payload.record, payload.parent_link_id)
    state.record(payload.record)
    state.versions[event.event_id] = payload
    state.version_keys[version_key] = event.event_id
    state.record_versions.setdefault(payload.record.record_id, []).append(event.event_id)
    state.positions[event.event_id] = event.sequence
    state.saw(payload.record, payload.observed_at)


def _validate_parent_link(state: "State", record: SourceKey, link_id: str) -> None:
    parent = state.holdings.get(link_id)
    if (
        parent is None
        or parent.ended_event is not None
        or not isinstance(link := parent.event.payload, Link)
        or link.record == record
        or link.record.source != record.source
        or state.record_link(record) is not None
    ):
        raise ValueError(
            "fragment version requires another record's active link in the same source"
        )
