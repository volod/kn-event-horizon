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
    changes = {item.slot: item for item in payload.changes}
    if len(changes) != len(payload.changes):
        raise ValueError("duplicate field changes")
    hashes = {item.field_id: item for item in version.field_hashes}
    members: dict[tuple[str, str | None], str] = {
        (item.field_id, member.item_key): member.digest
        for item in version.field_hashes
        for member in item.items or ()
    }
    for change in payload.changes:
        _validate_change(change, hashes.get(change.field_id), members.get(change.slot))
    if members.keys() - changes.keys():
        raise ValueError("change set must account for every stated set item")
    state.changes[event.event_id] = payload
    state.version_changes[payload.version_id] = event.event_id
    state.positions[event.event_id] = event.sequence


def _validate_change(change: FieldChange, field: FieldHash | None, member_hash: str | None) -> None:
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
