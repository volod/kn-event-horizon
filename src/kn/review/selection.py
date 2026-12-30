"""Canonical selection reviews and source dispute rates from applied shared decisions."""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import datetime

from kn.evidence.ranking import Reviews, ReviewSnapshot
from kn.evidence.vocabulary import FACT_REVIEW_KINDS
from kn.review.model import Decision, Request, Target
from kn.review.protocol import project


def active(events: Iterable[Decision]) -> tuple[Decision, ...]:
    groups: dict[Target, list[Decision]] = defaultdict(list)
    for event in events:
        groups[event.target].append(event)
    heads: list[Decision] = []
    for target, values in groups.items():
        state = project(values, target)
        if len(state.heads) == 1:
            heads.extend(value for value in values if value.decision_id == state.heads[0])
    return tuple({event.decision_id: event for event in heads}.values())


def accepts(event: Request) -> bool:
    return event.outcome in {"accept", "supersede"}


def _choices(events: Iterable[Decision]) -> list[tuple[str, Decision]]:
    """The claim of each active fact decision, in recording order.

    Of decisions recorded together a rejection comes last. The reviewer and the request ID, which no
    two decisions share, order the rest, so the order in which storage returns them never matters.
    """
    ordered = sorted(
        active(events),
        key=lambda each: (each.recorded_at, not accepts(each), each.reviewer, each.request_id),
    )
    return [
        (choice.selected, event)
        for event in ordered
        if (choice := event.queue) is not None
        and choice.kind in FACT_REVIEW_KINDS
        and choice.selected is not None
        and event.outcome != "revoke"
    ]


def latest(events: Iterable[Decision]) -> dict[str, Decision]:
    """The decision that holds for each claim: the latest one of all its review items."""
    return dict(_choices(events))


def _snapshot(events: Iterable[Decision], instant: datetime) -> ReviewSnapshot:
    """Accepted outcomes at the instant; a claim keeps the time of the latest decision about it."""
    choices = _choices(event for event in events if event.recorded_at <= instant)
    held = dict(choices)
    return ReviewSnapshot(
        at=instant,
        selected={key: event.recorded_at for key, event in held.items() if accepts(event)},
        rejected={key: event.recorded_at for key, event in held.items() if not accepts(event)},
        decisions={event.decision_id: event.recorded_at for _, event in choices if accepts(event)},
    )


def accepted_reviews(events: Iterable[Decision]) -> Reviews:
    events = tuple(events)
    snapshots = tuple(
        _snapshot(events, at) for at in sorted({event.recorded_at for event in events})
    )
    if not snapshots:
        return Reviews()
    last = snapshots[-1]
    return Reviews(
        selected=last.selected,
        rejected=last.rejected,
        decisions=last.decisions,
        snapshots=snapshots,
    )


def dispute_rates(
    events: Iterable[Decision], sources: Mapping[str, str]
) -> list[dict[str, object]]:
    """One reviewed claim per source; explicit rejection or a losing candidate is disputed."""
    reviewed: set[str] = set()
    disputed: set[str] = set()
    choices = _choices(events)
    held = dict(choices)
    for claim, event in choices:
        if accepts(event) and event.queue is not None:
            reviewed.update(event.queue.candidates)
            disputed.update(set(event.queue.candidates) - {claim})
        elif held[claim] is event:
            reviewed.add(claim)
            disputed.add(claim)
    totals: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for key in sorted(reviewed & sources.keys()):
        totals[sources[key]][0] += 1
        totals[sources[key]][1] += int(key in disputed)
    return [
        {"source_id": source, "reviewed": count, "disputed": lost, "dispute_rate": lost / count}
        for source, (count, lost) in sorted(totals.items())
    ]
