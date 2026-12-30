"""Crawler mapping inputs, delivery validation and replay checks of tracked history."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from kn.evidence.values import Missing, TextValue
from kn.identity.events import event
from kn.identity.model import ChangeSet, FieldChange, Seen, Unlink
from kn.identity.state import replay
from kn.identity.tracking import mapping
from kn.identity.tracking.delivery import Statement
from kn.identity.tracking.slots import baseline
from kn.review.model import digest
from tests.identity.tracking_fixtures import (
    DOCUMENTS,
    FRAGMENT,
    PACKAGE,
    PRICE,
    RECORD,
    SOURCE,
    T0,
    MemoryClaims,
    delivery,
    documents,
    link_existing,
    linked_journal,
    package,
    price,
    track,
)
from tests.sample_keys import archive_id

MAPPING = {
    "record_key": ["publisher", "id"],
    "version_field": "updated",
    "fields": [
        {"native": "price", "field_id": PRICE},
        {"native": "package", "field_id": "part.package"},
        {"native": "notes", "field_id": "part.notes"},
    ],
    "time_fields": [{"native": "updated", "semantics": "updated_at", "timezone": "UTC"}],
}


def test_mapping_reads_keys_versions_times_and_stated_fields() -> None:
    native = {
        "publisher": "acme",
        "id": "00042",
        "updated": "2026-04-01T08:00:00",
        "price": "1.20",
        "package": "  ",
        "ignored": "x",
    }
    key = mapping.record_key(MAPPING, SOURCE, native)
    assert key.key == '["acme","00042"]' and key.source == SOURCE
    single = {**MAPPING, "record_key": ["id"]}
    assert mapping.record_key(single, SOURCE, native).key == "00042"
    assert mapping.version(MAPPING, native) == "2026-04-01T08:00:00"
    assert mapping.updated_at(MAPPING, native) == datetime(2026, 4, 1, 8, tzinfo=UTC)
    assert mapping.stated(MAPPING, native) == {PRICE: "1.20", "part.package": None}
    assert mapping.ordering(MAPPING) == "updated"
    assert mapping.ordering({**MAPPING, "version_field": "revision"}) == "version"
    assert mapping.ordering({"record_key": ["id"], "fields": []}) == "fetch"


@pytest.mark.parametrize(
    "native,error",
    [
        ({"publisher": "acme", "id": ""}, "record_key_missing"),
        ({"publisher": "acme"}, "record_key_missing"),
        ({"publisher": "acme", "id": True}, "record_key_missing"),
        ({"publisher": "acme", "id": 1.5}, "text or integers"),
    ],
)
def test_mapping_refuses_missing_or_untyped_keys(native, error) -> None:
    with pytest.raises(ValueError, match=error):
        mapping.record_key(MAPPING, SOURCE, native)


def test_a_naive_updated_time_needs_a_declared_zone() -> None:
    fields = [{"native": "updated", "semantics": "updated_at"}]
    with pytest.raises(ValueError, match="time_invalid"):
        mapping.updated_at({**MAPPING, "time_fields": fields}, {"updated": "2026-04-01T08:00"})
    formatted = [{"native": "updated", "semantics": "updated_at", "format": "%d.%m.%Y %z"}]
    value = mapping.updated_at(
        {**MAPPING, "time_fields": formatted}, {"updated": "01.04.2026 +0300"}
    )
    assert value == datetime(2026, 3, 31, 21, tzinfo=UTC)


@pytest.mark.parametrize(
    "changes,error",
    [
        ({"ordering": "version"}, "numeric version"),
        ({"ordering": "version", "version": "v7"}, "numeric version"),
        ({"ordering": "updated"}, "updated time"),
        ({"parent": RECORD}, "parent record"),
        ({"origin_uri": "https://user:secret@example.test/a"}, "credential"),
        ({"statements": (price("1"), price("2"))}, "each field once"),
    ],
)
def test_deliveries_refuse_unusable_inputs(changes, error) -> None:
    with pytest.raises(ValidationError, match=error):
        delivery(fetch=1, **changes)


def test_statements_leave_empty_values_to_tracking() -> None:
    with pytest.raises(ValidationError, match="null value"):
        Statement(field_id=PRICE, value=Missing(reason="source_empty"), locator="/p")
    with pytest.raises(ValidationError, match="blank text"):
        Statement(field_id=PRICE, value=TextValue(text=" ", language="und"), locator="/p")
    # A stated, disclosed absence is a value; only tracking records `source_empty`.
    assert Statement(field_id=PRICE, value=Missing(reason="not_disclosed"), locator="/p")
    empty = Statement(field_id=PRICE, original_value="", locator="/p")
    assert empty.digest == Statement(field_id=PRICE, original_value="n/a", locator="/q").digest
    assert empty.digest != price("1").digest != price("1.0").digest


A, B = digest("a"), digest("b")


@pytest.mark.parametrize(
    "change,previous,current",
    [
        ("added", A, B),
        ("added", None, None),
        ("changed", A, A),
        ("changed", None, B),
        ("emptied", A, None),
        ("unchanged", A, B),
        ("unchanged", None, None),
        ("not_stated", A, B),
        ("outdated", A, B),
        ("outdated", None, None),
    ],
)
def test_field_changes_refuse_inconsistent_hashes(change, previous, current) -> None:
    with pytest.raises(ValidationError, match="inconsistent hashes"):
        FieldChange(field_id=PRICE, change=change, previous_hash=previous, current_hash=current)


@pytest.mark.parametrize(
    "change,previous,current",
    [("unchanged", A, A), ("not_stated", A, None), ("outdated", None, B)],
)
def test_a_newer_reading_is_stated_again_only_after_a_late_claim(change, previous, current) -> None:
    hashes = {"previous_hash": previous, "current_hash": current}
    with pytest.raises(ValidationError, match="only after a late claim"):
        FieldChange(field_id=PRICE, change=change, restated_by=(A,), **hashes)


def test_an_observation_states_its_reading_again_once() -> None:
    with pytest.raises(ValidationError, match="again once"):
        FieldChange(field_id=PRICE, change="added", current_hash=B, restated_by=(A, A))


def _append(events, payload):
    return (
        *events,
        event(
            payload,
            previous=events[-1],
            occurred_at=T0 + timedelta(days=1),
            actor="engine:fixture",
            reason="Test",
            evidence="archive:test",
        ),
    )


def test_replay_refuses_invalid_fragment_links(tmp_path: Path) -> None:
    journal, kn_id = linked_journal(tmp_path)
    mint, parent_link = journal.read()
    fragment = delivery(price("1"), fetch=1, record=FRAGMENT)
    parent = fragment.version_payload(parent_link_id=parent_link.event_id)
    other_source = fragment.model_copy(
        update={"record": FRAGMENT.model_copy(update={"source": "fixture:other"})}
    )
    cross_source = other_source.version_payload(parent_link_id=parent_link.event_id)
    own_record = delivery(price("1"), fetch=1).version_payload(parent_link_id=parent_link.event_id)
    no_link = fragment.version_payload(parent_link_id=mint.event_id)
    for payload in (cross_source, own_record, no_link):
        with pytest.raises(ValueError, match="another record's active link"):
            replay(_append(journal.read(), payload))
    closed = _append(journal.read(), Unlink(record=RECORD, kn_id=kn_id))
    with pytest.raises(ValueError, match="another record's active link"):
        replay(_append(closed, parent))
    link_existing(journal, FRAGMENT, kn_id)
    with pytest.raises(ValueError, match="another record's active link"):
        replay(_append(journal.read(), parent))


def test_replay_checks_change_set_hashes_and_sightings(tmp_path: Path) -> None:
    journal, _ = linked_journal(tmp_path)
    track(journal, MemoryClaims(), delivery(price("1"), fetch=1))
    events = journal.read()
    state = replay(events)
    (version_id,) = state.record_versions[RECORD.record_id]
    with pytest.raises(ValueError, match="already has a change set"):
        replay(_append(events, ChangeSet(version_id=version_id, changes=())))
    wrong = FieldChange(field_id=PRICE, change="added", current_hash=A)
    with pytest.raises(ValueError, match="field hashes"):
        replay(_append(events[:-1], ChangeSet(version_id=version_id, changes=(wrong,))))
    seen = {"archive_record_id": archive_id("warc:2"), "observed_at": T0}
    with pytest.raises(ValueError, match="known source version"):
        replay(_append(events, Seen(version_id=A, fetch_id=archive_id("fetch-2"), **seen)))
    with pytest.raises(ValueError, match="already seen"):
        replay(_append(events, Seen(version_id=version_id, fetch_id=archive_id("fetch-1"), **seen)))
    twice = _append(events, Seen(version_id=version_id, fetch_id=archive_id("fetch-2"), **seen))
    assert replay(twice).last_seen[RECORD.record_id] == T0 + timedelta(hours=1)
    with pytest.raises(ValueError, match="already seen"):
        replay(_append(twice, Seen(version_id=version_id, fetch_id=archive_id("fetch-2"), **seen)))


def test_replay_refuses_a_late_change_in_a_wrong_place(tmp_path: Path) -> None:
    """The late version 1 states the package that version 6 leaves empty."""
    journal, kn_id = linked_journal(tmp_path)
    link_existing(journal, FRAGMENT, kn_id)
    claims = MemoryClaims()
    numbered = {"ordering": "version"}
    track(journal, claims, delivery(package("SOT-0"), fetch=1, version="3", **numbered))
    track(journal, claims, delivery(price("1"), fetch=2, version="4", **numbered))
    other = delivery(package(None), fetch=3, version="5", record=FRAGMENT, **numbered)
    track(journal, claims, other)
    empty = delivery(package(None), fetch=4, version="6", **numbered)
    track(journal, claims, empty)
    late = delivery(package("SOT-0"), fetch=5, version="1", **numbered)
    events = _append(journal.read(), late.version_payload(parent_link_id=None))
    state = replay(events)
    versions = {item.version: key for key, item in state.versions.items()}
    (field,) = state.versions[versions["1"]].field_hashes

    def changed(before: str | None, *restated_by: str) -> ChangeSet:
        change = FieldChange(
            field_id=PACKAGE, change="added", current_hash=field.digest, restated_by=restated_by
        )
        return ChangeSet(version_id=versions["1"], changes=(change,), before=before)

    right = _append(events, changed(versions["3"], versions["6"]))
    assert replay(right).restated == {RECORD.record_id}
    # It is unknown, is of another record, or is itself without a change set.
    for wrong in (A, versions["5"], versions["1"]):
        with pytest.raises(ValueError, match="requires a tracked one of its record"):
            replay(_append(events, changed(wrong)))
    # As before, or it does not state the field.
    for wrong in (A, versions["4"], versions["5"], versions["1"]):
        with pytest.raises(ValueError, match="observation that states the field"):
            replay(_append(events, changed(versions["3"], wrong)))
    with pytest.raises(ValueError, match="another reading than the late claim"):
        replay(_append(events, changed(versions["3"], versions["3"])))
    with pytest.raises(ValueError, match="only a late version"):
        replay(_append(events, changed(None, versions["6"])))
    # The next delivery compares the history with the claims that it gives.
    with pytest.raises(ValueError, match="other observations than those that repeat"):
        baseline(replay(right), RECORD)


def test_replay_refuses_a_late_sighting_in_a_wrong_place(tmp_path: Path) -> None:
    journal, _ = linked_journal(tmp_path)
    claims = MemoryClaims()
    for fetch in (1, 3):
        track(journal, claims, delivery(price("1"), fetch=fetch))
    late = {"fetch_id": archive_id("fetch-2"), "archive_record_id": archive_id("warc:2")}
    events = journal.read()
    version_id = events[-1].payload.version_id
    payload = Seen(version_id=version_id, observed_at=T0 + timedelta(hours=2), **late, before=A)
    with pytest.raises(ValueError, match="requires a tracked one of its record"):
        replay(_append(events, payload))
    placed = payload.model_copy(update={"before": events[-1].event_id})
    known = baseline(replay(_append(events, placed)), RECORD)
    assert [item.observed_at.hour - T0.hour for item in known.timeline] == [1, 2, 3]


def test_replay_refuses_an_outdated_change_that_its_version_does_not_state(tmp_path: Path) -> None:
    journal, _ = linked_journal(tmp_path)
    version = delivery(price("1"), fetch=1, sets=(documents("a"),))
    events = _append(journal.read(), version.version_payload(parent_link_id=None))
    version_id = events[-1].event_id
    hashes = {item.field_id: item for item in replay(events).versions[version_id].field_hashes}

    def outdated(field_id: str, current: str, item_key: str | None = None) -> FieldChange:
        return FieldChange(
            field_id=field_id, item_key=item_key, change="outdated", current_hash=current
        )

    stated = outdated(DOCUMENTS, hashes[DOCUMENTS].digest)
    assert replay(_append(events, ChangeSet(version_id=version_id, changes=(stated,))))
    (member,) = hashes[DOCUMENTS].items
    for wrong in (
        outdated(PACKAGE, A),
        outdated(DOCUMENTS, A),
        outdated(DOCUMENTS, member.digest, member.item_key),
    ):
        with pytest.raises(ValueError, match="names a stated field with its hash"):
            replay(_append(events, ChangeSet(version_id=version_id, changes=(wrong,))))
    with pytest.raises(ValueError, match="account for every stated set item"):
        replay(_append(events, ChangeSet(version_id=version_id, changes=())))


def test_a_version_names_each_field_that_it_leaves_empty(tmp_path: Path) -> None:
    item = delivery(price("1"), package(None), fetch=1, sets=(documents("a"),))
    version = item.version_payload(parent_link_id=None)
    assert version.blanks is not None
    blanks = {blank.field_id: blank for blank in version.blanks.fields}
    assert set(blanks) == {PACKAGE, DOCUMENTS}
    data = version.model_dump()
    unknown = {**blanks[PACKAGE].model_dump(), "field_id": "part.unknown"}
    for wrong in (
        (blanks[PACKAGE],),
        (*blanks.values(), blanks[PACKAGE]),
        (*blanks.values(), unknown),
    ):
        data["blanks"] = {**version.blanks.model_dump(), "fields": wrong}
        with pytest.raises(ValidationError, match="blanks must name each stated set"):
            type(version).model_validate(data)
    assert delivery(price("1"), fetch=1).version_payload(parent_link_id=None).blanks is None
