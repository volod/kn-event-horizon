"""The identifiers of an export: each object keeps its own, and a merge adds only its proof."""

from datetime import UTC, datetime
from typing import Any

import pytest

from kn.evidence.ranking import Audience
from kn.identity.events import Event, event
from kn.identity.model import Attribute, Identifier, Merge, Mint, Payload, SourceKey
from kn.identity.projection import rows
from kn.identity.state import replay
from kn.interchange.errors import InterchangeError
from kn.interchange.export.model import Snapshot
from kn.interchange.export.package import build_package
from kn.interchange.export.query import assemble
from kn.interchange.import_read import open_package
from kn.interchange.load import load
from kn.quality.project_root import discover_project_root
from tests.interchange.builders import FAMILY, ORG, OTHER_PART, PART, SUCCESSOR

START = datetime(2026, 1, 1, tzinfo=UTC)
MERGED = datetime(2026, 3, 1, tzinfo=UTC)
ENDED = datetime(2026, 5, 1, tzinfo=UTC)
AS_OF = "2026-06-15T00:00:00Z"
ISSUER = "fixture"
PRIVATE = "vendor_account"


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


def _open(snapshot: Snapshot) -> dict[str, tuple[str, tuple[tuple[str, str], ...]]]:
    """The merges that a reader of the package accepts."""
    contract = load(discover_project_root())
    payload = build_package(
        snapshot, contract, Audience(), producer_instance_id="fixture", watermark=None
    )
    merges = open_package(payload, contract).merges
    return {key: (merge.survivor, merge.shared) for key, merge in merges.items()}


OWN = ("authoritative", "2026-01-01T00:00:00Z", None)
OBSERVED = ("authoritative", "2026-03-01T00:00:00Z", None)


@pytest.mark.parametrize("survivor_holds", [False, True])
def test_a_merge_states_its_proof_on_both_objects(survivor_holds: bool) -> None:
    value, other = ("1", ORG) if not survivor_holds else ("2", PART)
    snapshot = _snapshot(
        _key(PART, "1"),
        _key(ORG, "2"),
        _key(OTHER_PART, "3"),
        _merge(PART, ORG, _key(other, value, MERGED)),
    )
    # The observation keeps the interval that the merge event gives it.
    assert _stated(snapshot, PART) == {"1": OWN} | ({"2": OBSERVED} if survivor_holds else {})
    assert _stated(snapshot, ORG) == {"2": OWN} | ({} if survivor_holds else {"1": OBSERVED})
    assert _stated(snapshot, OTHER_PART) == {"3": OWN}
    assert _open(snapshot) == {PART: (ORG, (("gtin", value),))}


def test_a_survivor_states_the_proofs_of_the_objects_merged_before_it() -> None:
    snapshot = _snapshot(
        _key(PART, "1"),
        _key(ORG, "2"),
        _key(OTHER_PART, "3"),
        _merge(PART, ORG, _key(ORG, "1", MERGED)),
        _merge(ORG, OTHER_PART, _key(OTHER_PART, "2", MERGED)),
    )
    assert _stated(snapshot, PART) == {"1": OWN}
    assert _stated(snapshot, ORG) == {"1": OBSERVED, "2": OWN}
    assert _stated(snapshot, OTHER_PART) == {"1": OWN, "2": OBSERVED, "3": OWN}
    assert {key: merge[0] for key, merge in _open(snapshot).items()} == {
        PART: OTHER_PART,
        ORG: OTHER_PART,
    }


def test_an_object_without_an_identifier_of_its_own_keeps_what_it_holds() -> None:
    snapshot = _snapshot(
        _key(PART, "1"), _key(PART, "4"), _merge(PART, ORG, _key(ORG, "1", MERGED))
    )
    assert _stated(snapshot, ORG) == {"1": OWN, "4": OWN}


def test_a_merge_without_a_proof_states_nothing_new() -> None:
    snapshot = _snapshot(_key(PART, "1"), _key(ORG, "2"), _merge(PART, ORG))
    assert (_stated(snapshot, PART), _stated(snapshot, ORG)) == ({"1": OWN}, {"2": OWN})
    with pytest.raises(InterchangeError, match="shared authoritative identifier"):
        _open(snapshot)


@pytest.mark.parametrize("renewed", [False, True])
def test_an_expired_proof_counts_only_after_a_renewal(renewed: bool) -> None:
    events = [
        _key(PART, "1", valid_to=ENDED),
        _key(ORG, "2"),
        _merge(PART, ORG, _key(ORG, "1", MERGED)),
    ]
    if renewed:
        events.append(_key(ORG, "1", ENDED))
    snapshot = _snapshot(*events)
    if renewed:
        assert _open(snapshot) == {PART: (ORG, (("gtin", "1"),))}
        return
    assert _stated(snapshot, PART) == {"1": (*OWN[:2], "2026-05-01T00:00:00Z")}
    with pytest.raises(InterchangeError, match="shared authoritative identifier"):
        _open(snapshot)


def test_a_private_proof_stays_beside_the_value_of_another_issuer() -> None:
    private = {"namespace": PRIVATE}
    snapshot = _snapshot(
        _key(OTHER_PART, "42", **private | {"issuer": "other"}),
        _key(PART, "42", **private),
        _key(ORG, "2"),
        _merge(PART, ORG, _key(ORG, "42", MERGED, **private)),
    )
    assert _stated(snapshot, OTHER_PART)["42"][0] == "source_qualified"
    assert _open(snapshot) == {PART: (ORG, ((PRIVATE, "42"),))}


def test_a_private_value_that_proves_two_merges_proves_neither() -> None:
    first, second = {"namespace": PRIVATE}, {"namespace": PRIVATE, "issuer": "other"}
    snapshot = _snapshot(
        _key(PART, "42", **first),
        _key(FAMILY, "42", **second),
        _merge(PART, ORG, _key(ORG, "42", MERGED, **first)),
        _merge(FAMILY, SUCCESSOR, _key(SUCCESSOR, "42", MERGED, **second)),
    )
    for kn_id in (PART, ORG, FAMILY, SUCCESSOR):
        assert _stated(snapshot, kn_id)["42"][0] == "source_qualified"
