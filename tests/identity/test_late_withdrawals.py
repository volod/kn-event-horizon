"""A rebuild after the page of a late value, or one around it, was withdrawn."""

from collections.abc import Collection
from itertools import product
from pathlib import Path

import pytest

from kn.evidence.model import Claim
from kn.evidence.records import Record
from kn.identity.tracking.delivery import Delivery, Statement
from tests.every_case import every_case
from tests.identity.tracking_fixtures import (
    PRICE,
    MemoryClaims,
    delivery,
    documents,
    linked_journal,
    price,
    track,
)


class Purged(MemoryClaims):
    """The rows of a rebuilt database, where a withdrawn claim leaves only its identity."""

    def __init__(self, claims: Collection[Claim], fetches: Collection[str]) -> None:
        super().__init__()
        left = [item for item in claims if item.evidence.fetch_id in fetches]
        self.gone = {item.key: item for item in left}
        self.pages = {str(item.evidence.archive_record_id) for item in left}

    def store(self, rows: tuple[Record, ...]) -> int:
        return super().store(tuple(row for row in rows if row.key not in self.gone))


def _page(number: int, *statements: Statement, members: str = "") -> Delivery:
    return delivery(*statements, fetch=number, sets=(documents(*members),))


# What the pages of one record state, in the order of their fetches.
REPEATED = (_page(1, price("1"), members="ab"), _page(2, price("2"), members="b"))
REPEATED += (_page(3, price("1"), members="ab"), _page(4, price("1"), members="ab"))
EMPTIED = (_page(1, price("1"), members="a"), _page(2, price("2"), members="b"))
EMPTIED += (_page(3, Statement(field_id=PRICE, locator="/price")), _page(4))


@pytest.mark.parametrize("pages", [REPEATED, EMPTIED], ids=["repeated", "emptied"])
@every_case(("late", "gone"), product([0, 1, 2], [0, 1, 2, 3]))
def test_a_rebuild_without_one_page_keeps_the_other_claims(
    tmp_path: Path, pages: tuple[Delivery, ...], late: int, gone: int
) -> None:
    journal, _ = linked_journal(tmp_path)
    order = [page for page in pages if page is not pages[late]] + [pages[late]]
    claims = MemoryClaims()
    for page in order:
        track(journal, claims, page)
    events, withdrawn = journal.read(), {pages[gone].fetch_id}
    remaining = [page for page in order if page is not pages[gone]]
    kept = {
        key: row.precedes
        for key, row in claims.claims.items()
        if row.evidence.fetch_id not in withdrawn
    }
    for _ in range(2):
        restored = Purged(claims.claims.values(), withdrawn)
        for page in remaining:
            track(journal, restored, page)
        assert journal.read() == events
        own = {key: row.precedes for key, row in restored.claims.items() if row.renews is None}
        assert own == kept
        _stand_in_for_what_a_kept_page_states(claims, restored)


def _stand_in_for_what_a_kept_page_states(claims: MemoryClaims, restored: MemoryClaims) -> None:
    """A claim that renews a withdrawn one has its value and place, and the evidence of a kept page."""
    renewed = [row for row in restored.claims.values() if row.renews is not None]
    assert len({row.renews for row in renewed}) == len(renewed)
    for row in renewed:
        ended = claims.claims[str(row.renews)]
        assert ended.key in restored.gone and row.evidence.archive_record_id not in restored.pages
        assert (row.field_id, row.source_item_key, row.value) == (
            ended.field_id,
            ended.source_item_key,
            ended.value,
        )
        assert (row.supersedes, row.precedes) == (ended.supersedes, ended.precedes)


def test_a_rebuild_waits_for_the_page_whose_claim_another_one_follows(tmp_path: Path) -> None:
    """Page 5 repeats the first value twice over, and its claim follows that of page 3."""
    journal, _ = linked_journal(tmp_path)
    pages = [_page(number, price(value)) for number, value in enumerate("12121", 1)]
    order = [pages[at] for at in (0, 4, 2, 1, 3)]
    claims = MemoryClaims()
    for page in order:
        track(journal, claims, page)
    withdrawn = {pages[1].fetch_id, pages[3].fetch_id}
    restored = Purged(claims.claims.values(), withdrawn)
    for page in order[:3]:
        track(journal, restored, page)
    kept = {
        key: row for key, row in claims.claims.items() if row.evidence.fetch_id not in withdrawn
    }
    assert len(kept) == 3 and restored.claims == kept


def test_a_late_value_gets_no_claim_when_the_repeat_after_it_lost_its_evidence(
    tmp_path: Path,
) -> None:
    """Without the newer claim the late value would become the current one."""
    journal, _ = linked_journal(tmp_path)
    first, late, again, _ = REPEATED
    claims = MemoryClaims()
    track(journal, claims, first)
    track(journal, claims, again)
    restored = Purged(claims.claims.values(), {again.fetch_id})
    track(journal, restored, first)
    tracked, _, _ = track(journal, restored, late)
    assert {item.change for item in tracked.changes if item.field_id == PRICE} == {"outdated"}
    assert restored.current()[PRICE].original_value == "1"
