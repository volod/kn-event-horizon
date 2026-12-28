"""The identifiers of an export: each object states those that were recorded for its KN ID."""

from datetime import UTC, datetime
from typing import Any

from kn.identity.events import Event, event
from kn.identity.model import Attribute, Identifier, Merge, Mint, Payload, SourceKey
from kn.identity.projection import rows
from kn.identity.state import replay
from kn.interchange.export.model import Snapshot
from kn.interchange.export.query import assemble
from tests.interchange.builders import FAMILY, ORG, OTHER_PART, PART, SUCCESSOR

START = datetime(2026, 1, 1, tzinfo=UTC)
MERGED = datetime(2026, 3, 1, tzinfo=UTC)
ENDED = datetime(2026, 5, 1, tzinfo=UTC)
AS_OF = "2026-06-15T00:00:00Z"
ISSUER = "fixture"
PRIVATE = "vendor_account"
GTIN = "04006381333931"
OTHER_GTIN = "05901234123457"
ADDITIONAL_GTIN = "00036000291452"


def _key(kn_id: str, value: str, start: datetime = START, **changes: Any) -> Identifier:
    fields = {"namespace": "gtin", "issuer": ISSUER, "authority": "authoritative"} | changes
    return Identifier(kn_id=kn_id, value=value, valid_from=start, **fields)


def _merge(source: str, survivor: str, proof: Identifier | None = None) -> Merge:
    return Merge(kn_id=source, survivor=survivor, authoritative=proof)


def _organization(kn_id: str, record: SourceKey) -> tuple[Payload, ...]:
    return (
        Mint(kn_id=kn_id, entity_class="core.organization", anchor=record),
        Attribute(
            kn_id=kn_id,
            field_id="organization.name",
            original=kn_id,
            normalized=kn_id,
            normalizer="legal-name-v1",
            profile_digest="a" * 64,
            record=record,
        ),
    )


def _proven(payload: Payload) -> bool:
    return isinstance(payload, Merge) and payload.authoritative is not None


def _snapshot(*payloads: Payload) -> Snapshot:
    """The snapshot after these events. Every object is an organization."""
    events: list[Event] = []
    named = [
        item
        for kn_id in (ORG, PART, OTHER_PART, FAMILY, SUCCESSOR)
        for item in _organization(kn_id, SourceKey(source="fixture", key=kn_id))
    ]
    for payload in [*named, *payloads]:
        later = isinstance(payload, Merge)
        events.append(
            event(
                payload,
                previous=events[-1] if events else None,
                occurred_at=MERGED if later else START,
                actor="engine:fixture",
                reason="Fixture history",
                evidence="archive:fixture",
                decision_ref="decision:fixture" if later and not _proven(payload) else None,
            )
        )
    held = rows(replay(events))
    tables = [held[name] for name in ("objects", "redirects", "identifiers", "attributes")]
    return assemble(*tables, held["lifecycle_events"], [], as_of=AS_OF)


def _stated(snapshot: Snapshot, kn_id: str) -> dict[str, tuple[str, str, str | None]]:
    (item,) = [item for item in snapshot.objects if item.kn_id == kn_id]
    return {
        key["native_id"]: (key["authority"], key["valid_from"], key.get("valid_to"))
        for key in item.identifiers
    }


OWN = ("authoritative", "2026-01-01T00:00:00Z", None)


def test_each_object_keeps_what_was_recorded_for_it_after_a_merge() -> None:
    """The proof of a merge belongs to its event. It adds no identifier to either object."""
    proven = _snapshot(
        _key(PART, GTIN), _key(ORG, OTHER_GTIN), _merge(PART, ORG, _key(ORG, GTIN[1:], MERGED))
    )
    decided = _snapshot(_key(PART, GTIN), _key(ORG, OTHER_GTIN), _merge(PART, ORG))
    for snapshot in (proven, decided):
        assert (_stated(snapshot, PART), _stated(snapshot, ORG)) == ({GTIN: OWN}, {OTHER_GTIN: OWN})


def test_an_object_without_an_identifier_of_its_own_states_what_it_holds() -> None:
    snapshot = _snapshot(
        _key(PART, GTIN),
        _key(PART, ADDITIONAL_GTIN),
        _merge(PART, ORG, _key(ORG, GTIN[1:], MERGED)),
    )
    assert _stated(snapshot, ORG) == {GTIN: OWN, ADDITIONAL_GTIN: OWN}
    assert _stated(snapshot, OTHER_PART) == {}


def test_the_last_record_of_an_identifier_is_current() -> None:
    snapshot = _snapshot(_key(PART, GTIN, valid_to=ENDED), _key(PART, GTIN, ENDED))
    assert _stated(snapshot, PART) == {GTIN: ("authoritative", "2026-05-01T00:00:00Z", None)}


def test_a_private_value_of_two_issuers_keeps_its_recorded_authority() -> None:
    snapshot = _snapshot(
        _key(PART, "42", namespace=PRIVATE),
        _key(ORG, "42", namespace=PRIVATE, issuer="other"),
    )
    assert _stated(snapshot, PART) == _stated(snapshot, ORG) == {"42": OWN}
