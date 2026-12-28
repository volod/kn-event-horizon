"""Matches of a refused load that a person can decide.

A load with a match that needs a review writes nothing else. Its reviews go to the identity journal,
where the review queue finds them. The decision links the record, and the repeated load then finds it.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from kn.engine.identities import UNMINTED
from kn.engine.outcomes import RunFailure
from kn.identity.events import Event
from kn.identity.journal import JournalDraft
from kn.identity.matching.ingest import review_event
from kn.identity.matching.observe import Observation
from kn.identity.model import Match
from kn.identity.profiles import Profile
from kn.identity.state import State, is_review, record_key


@dataclass(frozen=True, slots=True)
class OpenReview:
    """An observation whose match needs a person, and the archived record that is its evidence."""

    profile: Profile
    incoming: Observation
    match: Match
    evidence: str


class ReviewNeeded(RunFailure):
    """The load is refused until a person decides its reviews."""

    def __init__(self, reviews: Iterable[OpenReview]) -> None:
        super().__init__("integrity_lost", "blocked")
        self.reviews = tuple(reviews)


def is_answered(state: State, entry: Event) -> bool:
    """Whether a decision of this review linked its record or recorded what it observed."""
    return is_review(entry) and entry.event_id in state.answered


def offer(locked: JournalDraft, reviews: Sequence[OpenReview], *, actor: str) -> int:
    """Record the reviews that a person can decide here, and count them.

    A question that is still open with the same candidates is not asked again. A match with an object
    that only the refused load would create has no candidate here, or would record a name that nothing
    has. It stays out, and so does every review while an interrupted match waits for its own load.
    """
    state = locked.state
    if state.pending_match() is not None:
        return 0
    possible = [item for item in reviews if _is_decidable(state, item)]
    asked: list[Event] = []
    for item in possible:
        if not _is_open(state, item):
            previous = asked[-1] if asked else locked.head
            asked.append(
                review_event(
                    previous,
                    item.profile,
                    item.incoming,
                    item.match,
                    actor=actor,
                    evidence=item.evidence,
                )
            )
    locked.append_batch(tuple(asked))
    return len(possible)


def _is_decidable(state: State, item: OpenReview) -> bool:
    candidates = [candidate.kn_id for candidate in item.match.candidates]
    return (
        bool(candidates)
        and all(key in state.objects for key in candidates)
        and all(reading.value != UNMINTED for reading in item.incoming.attributes)
    )


def _is_open(state: State, item: OpenReview) -> bool:
    """The latest match of the record asks the same question. Only that one can be decided."""
    entry = state.requests.get(item.match.trace.request_digest)
    if entry is None or not is_review(entry):
        return False
    latest = state.record_matches.get(record_key(item.match.record))
    saved = entry.payload
    assert isinstance(saved, Match)
    return latest == entry.event_id and _candidates(saved) == _candidates(item.match)


def _candidates(match: Match) -> set[str]:
    return {candidate.kn_id for candidate in match.candidates}
