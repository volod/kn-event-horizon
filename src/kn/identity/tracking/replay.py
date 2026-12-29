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
    _validate_place(state, version.record, payload.before)
    for change in payload.changes:
        _validate_change(change, hashes.get(change.field_id), members.get(change.slot))
        if change.restated_by and payload.before is None:
            raise ValueError("only a late version comes before newer observations")
        _validate_restated(state, version, change, change.current_hash or "")
    _validate_members(payload, set(members))
    state.changes[event.event_id] = payload
    state.version_changes[payload.version_id] = event.event_id
    if any(change.restated_by for change in payload.changes):
        state.restated.add(version.record.record_id)
    _track(state, version.record, event)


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


def _validate_restated(state: "State", version: Version, change: FieldChange, held: str) -> None:
    """After a late claim, newer observations of its record state their own reading again."""
    for key in change.restated_by:
        newer = _tracked(state, key)
        stated = None if newer is None else newer.stated(change.field_id)
        if newer is None or newer.record != version.record or stated is None:
            raise ValueError("a late claim requires a tracked observation that states the field")
        items = {item.item_key: item.digest for item in stated.items or ()}
        again = stated.digest if stated.items is None else items.get(change.item_key or "", "")
        if again == held:
            raise ValueError("a newer observation states another reading than the late claim")


def _validate_place(state: "State", record: SourceKey, before: str | None) -> None:
    """A late version or sighting stands before another observation of its record."""
    if before is None:
        return
    newer = _tracked(state, before)
    if newer is None or newer.record != record:
        raise ValueError("a late observation requires a tracked one of its record that follows it")


def _tracked(state: "State", key: str) -> Version | None:
    """The version of an observation that has a place among the claims of its record."""
    seen = state.seen.get(key)
    version_id = key if seen is None else seen.version_id
    return state.versions[version_id] if version_id in state.version_changes else None


def _track(state: "State", record: SourceKey, event: Event) -> None:
    state.tracked.setdefault(record.record_id, []).append(event.event_id)
    state.positions[event.event_id] = event.sequence


def record_sighting(state: "State", payload: Seen, event: Event) -> None:
    version = state.versions.get(payload.version_id)
    if version is None:
        raise ValueError("a sighting requires a known source version")
    sighting = (payload.version_id, payload.fetch_id)
    if payload.fetch_id == version.fetch_id or sighting in state.sightings:
        raise ValueError("source version was already seen in this fetch")
    _validate_place(state, version.record, payload.before)
    state.sightings[sighting] = event.sequence
    state.seen[event.event_id] = payload
    _track(state, version.record, event)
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
