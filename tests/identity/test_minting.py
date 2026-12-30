"""UUIDv7 minting: exact milliseconds, refused instants and unchanged existing IDs."""

from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from uuid import RFC_4122, UUID

import pytest

from kn.identity import lifecycle, store
from kn.identity.events import event
from kn.identity.journal import UUID_RANDOM_BITS, Journal, LockedJournal, new_id
from kn.identity.lifecycle_reviews import ReviewDetails
from kn.identity.matching.ingest import record
from kn.identity.model import Merge, Mint, Reclassify, SourceKey
from kn.review.journal import Journal as ReviewJournal
from kn.review.protocol import Reviewer
from tests.identity.fixtures import KEY, NOW, OTHER
from tests.identity.test_matching import observation, profile

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
PRE_EPOCH = datetime(1969, 12, 31, 23, 59, 59, 999999, tzinfo=UTC)
EAST = timezone(timedelta(hours=1))
WEST = timezone(timedelta(hours=-1))
REFUSED = "outside 48-bit range"
CLASS = "core.organization"


def milliseconds(kn_id: str) -> int:
    parsed = UUID(kn_id.removeprefix("kn:"))
    assert parsed.version == 7
    assert parsed.variant == RFC_4122
    return parsed.int >> 80


def mint(
    locked: LockedJournal, key: SourceKey, occurred_at: datetime, entity_class: str = CLASS
) -> str:
    return locked.mint(
        key,
        entity_class,
        occurred_at=occurred_at,
        actor="engine:test",
        reason="First sight",
        evidence="archive:test",
    )


@pytest.mark.parametrize(
    ("instant", "expected"),
    [
        (EPOCH, 0),
        (EPOCH + timedelta(microseconds=999), 0),
        (datetime(1970, 1, 1, 0, 0, 1, 1000, tzinfo=UTC), 1001),
        (datetime(1970, 1, 1, 0, 0, 1, 1999, tzinfo=UTC), 1001),
        (datetime(1970, 1, 1, 1, 0, 1, 1000, tzinfo=EAST), 1001),
        (datetime(1969, 12, 31, 23, 0, 1, 1000, tzinfo=WEST), 1001),
        (datetime(2026, 1, 1, tzinfo=UTC), 1767225600000),
        (datetime.max.replace(tzinfo=UTC), 253402300799999),
    ],
)
def test_new_ids_carry_the_exact_millisecond(instant: datetime, expected: int) -> None:
    assert milliseconds(new_id(instant)) == expected


@pytest.mark.parametrize("start", [EPOCH, NOW])
def test_every_millisecond_is_exact(start: datetime) -> None:
    first = milliseconds(new_id(start))
    found = [milliseconds(new_id(start + timedelta(milliseconds=item))) for item in range(5000)]
    assert found == [first + item for item in range(5000)]


@pytest.mark.parametrize(
    "instant",
    [
        PRE_EPOCH,
        EPOCH - timedelta(milliseconds=1),
        datetime(1970, 1, 1, 0, 59, 59, 999999, tzinfo=EAST),
        datetime.min.replace(tzinfo=UTC),
    ],
)
def test_instants_before_the_epoch_are_refused(instant: datetime) -> None:
    with pytest.raises(ValueError, match=REFUSED):
        new_id(instant)


def test_instants_without_an_offset_are_refused() -> None:
    with pytest.raises(ValueError, match="explicit UTC offset"):
        new_id(NOW.replace(tzinfo=None))


def test_ids_minted_in_one_millisecond_are_distinct(monkeypatch: pytest.MonkeyPatch) -> None:
    ids = {new_id(NOW) for _ in range(1000)}
    assert len(ids) == 1000
    assert len({milliseconds(item) for item in ids}) == 1

    # Every random bit reaches the ID, so different random values never give one ID.
    values = iter([0, *(1 << bit for bit in range(UUID_RANDOM_BITS))])
    monkeypatch.setattr("kn.identity.journal.secrets.randbits", lambda _: next(values))
    fixed = [new_id(NOW) for _ in range(UUID_RANDOM_BITS + 1)]
    assert len(set(fixed)) == UUID_RANDOM_BITS + 1
    assert len({milliseconds(item) for item in fixed}) == 1


def test_refused_mint_leaves_the_journal_unchanged(tmp_path: Path) -> None:
    journal = Journal(tmp_path)
    with journal.locked() as locked:
        first = mint(locked, KEY, NOW)
        before = journal.path.read_bytes()
        with pytest.raises(ValueError, match=REFUSED):
            mint(locked, OTHER, PRE_EPOCH)
        assert journal.path.read_bytes() == before
        second = mint(locked, OTHER, EPOCH)
    assert [item.payload.kn_id for item in Journal(tmp_path).read()] == [first, second]


def test_refused_match_mint_leaves_the_journal_unchanged(tmp_path: Path) -> None:
    journal = Journal(tmp_path)
    incoming = observation({"organization.name": "Fixture"})
    early = incoming.model_copy(update={"observed_at": PRE_EPOCH})
    with journal.locked() as locked:
        with pytest.raises(ValueError, match=REFUSED):
            record(locked, profile(), early, actor="engine:test", evidence="archive:test")
        assert locked.events == ()
        receipt = record(locked, profile(), incoming, actor="engine:test", evidence="archive:test")
    assert receipt.kn_id in Journal(tmp_path).state().objects


@pytest.mark.parametrize("merges", [True, False])
def test_a_change_to_disjoint_classes_is_refused_without_a_review_decision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, merges: bool
) -> None:
    """The packaged ontology says that no organization is a family."""
    journal = Journal(tmp_path)
    with journal.locked() as locked:
        known = mint(locked, KEY, NOW)
        family = mint(locked, OTHER, NOW, "core.product_family")
    before = journal.path.read_bytes()

    def apply(_connection, target: Journal, write):
        with target.locked() as locked:
            return write(locked)

    monkeypatch.setattr(store, "apply", apply)
    change = (
        Merge(kn_id=family, survivor=known)
        if merges
        else Reclassify(kn_id=known, added="core.product_family")
    )
    details = ReviewDetails(
        request_id="refused", performed_at=NOW, reason="Reviewed", evidence="archive:review"
    )
    reviewer = Reviewer("local:fixture", "human", True, frozenset({"workflow"}))
    with pytest.raises(ValueError, match="disjoint"):
        lifecycle.submit(None, journal, change, details, lambda: reviewer, lambda: NOW)
    assert journal.path.read_bytes() == before
    assert ReviewJournal(tmp_path).read() == ()


def test_ids_minted_with_the_old_arithmetic_replay_unchanged(tmp_path: Path) -> None:
    occurred_at = datetime(1970, 1, 1, 0, 0, 1, 1000, tzinfo=UTC)
    rounded = f"kn:{UUID(int=(1000 << 80) | (7 << 76) | (2 << 62) | 1)}"
    assert milliseconds(rounded) == 1000
    journal = Journal(tmp_path)
    saved = event(
        Mint(kn_id=rounded, entity_class=CLASS, anchor=KEY),
        previous=None,
        occurred_at=occurred_at,
        actor="engine:test",
        reason="First sight",
        evidence="archive:test",
    )
    assert journal.append(saved)
    before = journal.path.read_bytes()
    reopened = Journal(tmp_path)
    assert set(reopened.state().objects) == {rounded}
    with reopened.locked() as locked:
        assert mint(locked, KEY, occurred_at) == rounded
    assert reopened.path.read_bytes() == before


def test_journal_order_does_not_follow_the_id_timestamp(tmp_path: Path) -> None:
    with Journal(tmp_path).locked() as locked:
        later = mint(locked, KEY, NOW)
        earlier = mint(locked, OTHER, NOW - timedelta(days=1))
    assert earlier < later
    state = Journal(tmp_path).state()
    assert [item.payload.kn_id for item in state.events] == [later, earlier]
    assert list(state.objects) == [later, earlier]
