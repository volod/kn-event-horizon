"""Tracked statements feed the existing priority and accumulate policies."""

from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from kn.evidence.model import Claim, Confirmation
from kn.evidence.projection import history
from kn.evidence.ranking import Context
from kn.evidence.records import Time
from kn.evidence.selection import Subject
from kn.evidence.values import Missing, TextValue
from kn.identity.events import Event, event
from kn.identity.journal import Journal
from kn.identity.model import ChangeSet, FieldChange, FieldHash
from kn.identity.state import replay
from kn.identity.tracking.delivery import Delivery, SetItem, Statement
from kn.review.model import digest
from tests.evidence.selection_fixtures import policy
from tests.identity.tracking_fixtures import (
    ACTOR,
    DOCUMENTS,
    PACKAGE,
    RECORD,
    T0,
    MemoryClaims,
    delivery,
    documents,
    link_existing,
    linked_journal,
    price,
    track,
)


def test_tracked_revisions_replace_on_data_time(tmp_path: Path) -> None:
    journal, kn_id = linked_journal(tmp_path)
    newer = RECORD.model_copy(update={"key": "revision-2"})
    link_existing(journal, newer, kn_id)
    valid_from = Time(at=T0, precision="day")
    times = {
        "event": Time(at=T0 - timedelta(days=2), precision="hour"),
        "published": Time(at=T0 - timedelta(days=1), precision="minute"),
        "valid_from": Time(at=T0 + timedelta(days=1), precision="day"),
        "valid_to": Time(at=T0 + timedelta(days=366), precision="year"),
    }
    claims = MemoryClaims()
    older = Statement(
        field_id=DOCUMENTS,
        locator="/document",
        value=TextValue(text="rev A", language="und"),
        valid_from=valid_from,
        published=Time(at=T0 - timedelta(days=3), precision="day"),
    )
    revised = Statement(
        field_id=DOCUMENTS,
        locator="/document",
        value=TextValue(text="rev B", language="und"),
        **times,
    )
    track(journal, claims, delivery(older, fetch=1))
    _, (winner,), _ = track(journal, claims, delivery(revised, fetch=2, record=newer))
    assert isinstance(winner, Claim)
    for name, value in times.items():
        assert getattr(winner, name) == value
    for basis in ("valid_from", "published"):
        first, second = history(
            Subject.of(winner), claims.claims.values(), policy(timeBasis=basis), Context()
        )
        assert first.fact.claim_key != winner.key
        assert second.fact.claim_key == winner.key
        assert (second.fact.outcome, second.fact.deciding_criterion) == ("replaced", "data_time")


def test_accumulate_tracks_members_and_removes_only_the_records_support(tmp_path: Path) -> None:
    journal, kn_id = linked_journal(tmp_path)
    other = RECORD.model_copy(update={"key": "second-record"})
    link_existing(journal, other, kn_id)
    claims = MemoryClaims()
    deliveries = [
        delivery(fetch=1, sets=(documents("A"),)),
        delivery(fetch=2, sets=(documents("B"),), record=other),
        delivery(fetch=3, sets=(documents("A", "B", "C"),)),
        delivery(fetch=4, sets=(documents("B", "A", "C"),)),
        delivery(fetch=5, sets=(documents("A"),)),
        delivery(fetch=6),
        delivery(fetch=7, sets=(documents(),), record=other),
        delivery(fetch=8, sets=(documents(),)),
    ]
    tracked = [track(journal, claims, item) for item in deliveries]
    assert tracked[3][0].outcome == "seen"
    assert len(tracked[3][1]) == 3 and all(isinstance(row, Confirmation) for row in tracked[3][1])
    removed = [row for row in tracked[4][1] if isinstance(row, Claim)]
    assert len(removed) == 2 and all(row.change_kind == "emptied" for row in removed)
    assert {claims.claims[row.supersedes].value.text for row in removed} == {"B", "C"}
    assert not tracked[5][1]
    versions = history(
        Subject(kn_id, DOCUMENTS, "{}"),
        claims.claims.values(),
        policy(mode="accumulate"),
        Context(),
    )
    assert [{item.value.text for item in version.selection.chosen} for version in versions] == [
        {"A"},
        {"A", "B"},
        {"A", "B", "C"},
        {"A", "B"},
        {"A"},
    ]
    assert versions[-1].fact.knowledge_to == deliveries[-1].fetched_at + timedelta(minutes=1)
    restored = MemoryClaims()
    assert [track(journal, restored, item)[0] for item in deliveries] == [
        receipt[0] for receipt in tracked
    ]
    assert restored.claims == claims.claims and restored.confirmations == claims.confirmations
    assert all(track(journal, claims, item)[2] == 0 for item in deliveries)


@pytest.mark.parametrize("replay_existing", [True, False], ids=["replay", "regenerate"])
def test_tracking_bytes_and_evidence_keys_match_the_golden_journal(
    tmp_path: Path, replay_existing: bool
) -> None:
    original = (Path(__file__).parent / "data" / "tracking-v1.jsonl").read_bytes()
    journal = Journal(tmp_path)
    journal.path.parent.mkdir()
    lines = original.splitlines(keepends=True)
    initial = lines if replay_existing else lines[:2]
    journal.path.write_bytes(b"".join(initial))
    assert journal.read() == tuple(Event.model_validate_json(line) for line in initial)
    claims = MemoryClaims()
    results = [
        track(journal, claims, delivery(price(amount), fetch=i))
        for i, amount in enumerate(("1.20", "1.25", "1.25"), 1)
    ]
    assert [receipt[0].changes[0].change for receipt in results] == [
        "added",
        "changed",
        "unchanged",
    ]
    assert tuple(claims.claims) == (
        "claim-21150409004b880c8eeca88e09fc8e7a",
        "claim-2115040bbb3f8221b0765fdd0072ad6a",
    )
    assert tuple(claims.confirmations) == ("confirmation-212d936640b88d6c8b65267edb6fb4ed",)
    assert journal.path.read_bytes() == original


def test_member_precision_changes_and_reappearance_supersede_previous_claim(tmp_path: Path) -> None:
    journal, _ = linked_journal(tmp_path)
    claims = MemoryClaims()
    group = documents("A")
    day = SetItem(
        value=group.items[0].value,
        locator="/documents/0",
        published=Time(at=T0, precision="day"),
    )
    hour = day.model_copy(update={"published": Time(at=T0, precision="hour")})
    assert day.item_key == hour.item_key and day.digest != hour.digest
    timed = group.model_copy(update={"items": (day,)})
    groups = (timed, group.model_copy(update={"items": (hour,)}), documents(), timed)
    receipts = [
        track(journal, claims, delivery(fetch=i, sets=(item,))) for i, item in enumerate(groups, 1)
    ]
    assert [item[0].changes[0].change for item in receipts] == [
        "added",
        "changed",
        "removed",
        "changed",
    ]
    a, b, c, d = [receipt[1][0] for receipt in receipts]
    assert all(isinstance(item, Claim) for item in (a, b, c, d))
    assert (b.supersedes, c.supersedes, d.supersedes) == (a.key, b.key, c.key)
    assert c.evidence.locator == "/documents" and c.value == Missing(reason="source_empty")
    assert d.published == day.published


def test_first_set_supersedes_a_scalar_and_establishes_set_mode(tmp_path: Path) -> None:
    journal, _ = linked_journal(tmp_path)
    claims = MemoryClaims()
    scalar = Statement(
        field_id=DOCUMENTS, locator="/document", value=TextValue(text="A", language="und")
    )
    _, (original,), _ = track(journal, claims, delivery(scalar, fetch=1))
    tracked, (removed,), _ = track(journal, claims, delivery(fetch=2, sets=(documents(),)))
    assert [item.change for item in tracked.changes] == ["removed"]
    assert removed.supersedes == original.key and removed.source_item_key is None
    with pytest.raises(ValueError, match=r"already tracks .* as a set"):
        track(journal, claims, delivery(scalar, fetch=3))
    assert len(journal.read()) == 6
    assert track(journal, claims, delivery(scalar, fetch=1))[2] == 0


def test_a_scheduled_successor_keeps_its_revision_kind(tmp_path: Path) -> None:
    journal, _ = linked_journal(tmp_path)
    claims = MemoryClaims()
    first = Statement(
        field_id=PACKAGE,
        locator="/package",
        value=TextValue(text="A", language="und"),
        valid_from=Time(at=T0, precision="day"),
    )
    later = Statement(
        field_id=PACKAGE,
        locator="/package",
        value=TextValue(text="B", language="und"),
        valid_from=Time(at=T0 + timedelta(days=30), precision="day"),
        revision_kind="scheduled",
    )
    track(journal, claims, delivery(first, fetch=1))
    _, (successor,), _ = track(journal, claims, delivery(later, fetch=2))
    assert isinstance(successor, Claim)
    assert successor.revision_kind == "scheduled"
    assert successor.supersedes is not None


def test_delivery_refuses_ambiguous_sets_and_invalid_times() -> None:
    with pytest.raises(ValidationError, match="each item once"):
        documents("A", "A")
    with pytest.raises(ValidationError, match="each field once"):
        delivery(Statement(field_id=DOCUMENTS, locator="/"), fetch=1, sets=(documents(),))
    with pytest.raises(ValidationError, match="must state a value"):
        SetItem(value=Missing(reason="not_disclosed"), locator="/")
    same = Time(at=T0, precision="day")
    with pytest.raises(ValidationError, match="half-open interval"):
        Statement(field_id=DOCUMENTS, locator="/", valid_from=same, valid_to=same)


def test_a_delivery_whose_evidence_has_no_key_is_refused_before_the_journal() -> None:
    stated = delivery(fetch=1, sets=(documents("A"),)).model_dump()
    early = {
        "origin_uri": "https://example.org/a",
        "captured_at": T0.replace(year=1969),
        "curator": "analyst",
    }
    with pytest.raises(ValidationError, match="day_range"):
        Delivery.model_validate({**stated, "citation": early})
    with pytest.raises(ValidationError, match=r"shape\.size"):
        Delivery.model_validate({**stated, "origin_uri": "https://example.org/" + "a" * 66_000})


@pytest.mark.parametrize(
    "change",
    [
        {"locator": "/" + "a" * 66_000},
        {"original_unit": "g" * 66_000},
        {"value": TextValue(text="B", language="en" + "-abcdefgh" * 8_000)},
    ],
)
def test_a_delivery_checks_the_keys_of_every_statement(change: dict[str, Any]) -> None:
    first = Statement(field_id=DOCUMENTS, locator="/documents")
    later = Statement(field_id=PACKAGE, locator="/package").model_copy(update=change)
    with pytest.raises(ValidationError, match=r"shape\.size|key input"):
        delivery(first, later, fetch=1)
    group = documents("A")
    item = group.items[0].model_copy(update=change)
    with pytest.raises(ValidationError, match=r"shape\.size|key input"):
        delivery(
            first, fetch=1, sets=(group.model_copy(update={"field_id": PACKAGE, "items": (item,)}),)
        )


def test_replay_requires_matching_set_item_hashes(tmp_path: Path) -> None:
    journal, _ = linked_journal(tmp_path)
    group = documents("A")
    (member,) = group.field_hash().items
    tracked, _, _ = track(journal, MemoryClaims(), delivery(fetch=1, sets=(group,)))
    before = journal.read()[:-1]
    with pytest.raises(ValidationError, match="must bind"):
        FieldHash(field_id=DOCUMENTS, digest=member.digest, items=(member,))
    with pytest.raises(ValidationError, match="unique and ordered"):
        FieldHash(field_id=DOCUMENTS, digest=member.digest, items=(member, member))
    bad_hash = FieldChange(
        field_id=DOCUMENTS,
        item_key=member.item_key,
        change="added",
        current_hash=digest("invalid"),
    )
    bad_removal = FieldChange(
        field_id=DOCUMENTS,
        item_key=member.item_key,
        change="removed",
        previous_hash=member.digest,
    )
    for changes, message in (
        ((), "every stated set item"),
        ((bad_hash,), "version's field hashes"),
        ((bad_removal,), "stated set without that item"),
    ):
        invalid = event(
            ChangeSet(version_id=tracked.version_id, changes=changes),
            previous=before[-1],
            occurred_at=T0,
            actor=ACTOR,
            reason="Fixture",
            evidence="archive",
        )
        with pytest.raises(ValueError, match=message):
            replay((*before, invalid))
