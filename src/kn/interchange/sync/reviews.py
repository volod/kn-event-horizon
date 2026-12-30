"""Conflicts that wait for a reviewer: durable in the exchange journal, decided in the queue.

The journal line holds both values, so the queue shows them and a rebuild opens the same item again.
An accepted item keeps the counterpart value. A rejected one keeps the KN value, and the next plan
offers its write. Neither writes anything by itself.
"""

import json
import logging
from collections.abc import Sequence
from pathlib import Path
from typing import cast

from sqlalchemy.engine import Connection

from kn.evidence.facts import fact_key
from kn.evidence.reviews import ReviewItem
from kn.evidence.store import record
from kn.evidence.vocabulary import ReviewKind
from kn.interchange.ledger.keys import conflict_candidate
from kn.interchange.sync.journal import Event, Journal, exchange_journals
from kn.interchange.sync.model import OpenedConflict

logger = logging.getLogger(__name__)

_OPENED_BY = "kn.interchange.inventree.export"
_AUDIENCE = "internal"
# What each outcome of a decision selects, by the name of the value in the listed item.
SELECTS = {"accept": "counterpart_value", "reject": "kn_value"}


def candidate_of(item: OpenedConflict) -> str:
    return conflict_candidate(
        counterpart=item.counterpart_id,
        resource=item.resource,
        key=item.counterpart_key,
        series=item.series,
        field_id=item.field_id,
        kn_value=item.kn_value,
        counterpart_value=item.counterpart_value,
        last_receipt=item.last_receipt,
    )


def review_item(item: OpenedConflict) -> ReviewItem:
    return ReviewItem(
        kind=cast(ReviewKind, item.kind),
        kn_id=item.kn_id,
        field_id=item.field_id,
        fact_key=fact_key(item.kn_id, item.field_id, {}, _AUDIENCE),
        candidates=(candidate_of(item),),
        reason_code=item.reason_code,
        opened_by=_OPENED_BY,
        opened_at=item.opened_at,
    )


def open_conflicts(journal: Journal, found: Sequence[OpenedConflict]) -> tuple[ReviewItem, ...]:
    """Store the conflicts that are new, and return every item with its first opening time.

    A candidate names two values of one counterpart object, whichever KN object holds it. So a merge
    or a split gives no second question about them.
    """
    if not found:
        return ()
    with journal.locked() as locked:
        stored = {_question(item): item for item in _items(locked.events).values()}
        fresh: list[Event] = []
        wanted = [review_item(item) for item in found]
        for opened, item in zip(found, wanted, strict=True):
            if _question(item) not in stored:
                stored[_question(item)] = item
                fresh.append(("opened", opened))
        locked.append(fresh)
    return tuple(stored[_question(item)] for item in wanted)


def _question(item: ReviewItem) -> tuple[str, tuple[str, ...]]:
    return item.kind, item.candidates


def shown_conflicts(data_dir: Path) -> dict[str, dict[str, object]]:
    """What the queue shows for each exchange candidate, by its key."""
    return {
        (candidate := candidate_of(item)): {
            "candidate": candidate,
            "counterpart": item.counterpart_id,
            "resource": item.resource,
            "counterpart_key": item.counterpart_key,
            "series": item.series,
            "kn_value": json.loads(item.kn_value),
            "counterpart_value": json.loads(item.counterpart_value),
            "selects": dict(SELECTS),
        }
        for journal in exchange_journals(data_dir)
        for item in _opened(journal.read())
    }


def replay_conflicts(connection: Connection, data_dir: Path) -> int:
    """Open the review items of every journal again. Return how many were new."""
    items = [
        item for journal in exchange_journals(data_dir) for item in _items(journal.read()).values()
    ]
    added = record(connection, items)
    if items:
        logger.info("replayed exchange conflicts items=%s new=%s", len(items), added)
    return added


def _items(events: Sequence[Event]) -> dict[str, ReviewItem]:
    """Items by key. The first line of an item gives its opening time."""
    found: dict[str, ReviewItem] = {}
    for opened in _opened(events):
        item = review_item(opened)
        found.setdefault(item.key, item)
    return found


def _opened(events: Sequence[Event]) -> list[OpenedConflict]:
    return [body for _, body in events if isinstance(body, OpenedConflict)]
