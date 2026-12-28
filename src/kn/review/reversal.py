"""A decision that reverses an earlier decision about the same claim in another review item.

The first decision can be a mistake, so the latest one wins. A person must know that they reverse
it: the decision is refused with the earlier one, and it is recorded when it names that one.
"""

from collections.abc import Iterable

from kn.review.model import Decision, Request
from kn.review.selection import accepts, latest


class OpposedDecision(ValueError):
    """The earlier decision that the reviewer has to know before the claim changes again."""

    def __init__(self, earlier: Decision) -> None:
        super().__init__("an earlier decision about this claim has the opposite outcome")
        self.earlier = earlier

    def diagnostic(self) -> dict[str, str]:
        choice = self.earlier.queue
        assert choice is not None
        return {
            "decision_id": self.earlier.decision_id,
            "item_id": choice.item_id,
            "outcome": "accept" if accepts(self.earlier) else "reject",
            "reviewer": self.earlier.reviewer,
            "performed_at": self.earlier.performed_at.isoformat(),
            "reason": self.earlier.reason,
        }


def check_reversal(events: Iterable[Decision], request: Request) -> None:
    """Refuse an unnamed reversal, and a named decision that this request does not reverse."""
    earlier = _opposed(events, request)
    if request.override != (None if earlier is None else earlier.decision_id):
        if earlier is None:
            raise ValueError("the named decision does not oppose this one")
        raise OpposedDecision(earlier)


def _opposed(events: Iterable[Decision], request: Request) -> Decision | None:
    if request.queue is None or request.queue.selected is None or request.outcome == "revoke":
        return None
    earlier = latest(events).get(request.queue.selected)
    if earlier is None or earlier.target == request.target:
        return None
    return earlier if accepts(earlier) != accepts(request) else None
