"""Three-way actions, echo suppression and rank outcomes."""

import pytest

from kn.interchange.sync.compare import decide
from kn.interchange.sync.model import (
    ACTION_CLAIM,
    ACTION_NONE,
    ACTION_REVIEW,
    ACTION_UPDATE,
    FieldView,
)

FIELD = "part.mpn"


def _view(
    base: object,
    kn: object,
    counterpart: object,
    last: object | None,
    owner: str,
    claim_rank: str = "third_party",
    kn_rank: str = "first_party",
) -> FieldView:
    return FieldView(FIELD, owner, base, kn, counterpart, last, claim_rank, kn_rank)


@pytest.mark.parametrize(
    ("view", "state", "action", "echo", "claimed", "write"),
    [
        (_view("a", "a", "a", None, "kn"), "in_sync", ACTION_NONE, False, False, False),
        (_view("a", "b", "b", None, "kn"), "in_sync", ACTION_NONE, False, False, False),
        (_view("a", "b", "a", None, "kn"), "kn_changed", ACTION_UPDATE, False, False, True),
        (_view("a", "b", "a", None, "counterpart"), "kn_changed", ACTION_NONE, False, False, False),
        (_view("a", "a", "b", "b", "kn"), "counterpart_changed", ACTION_NONE, True, False, False),
        (
            _view("a", "a", "c", "b", "kn", "owner_entered", "unranked"),
            "counterpart_changed",
            ACTION_CLAIM,
            False,
            True,
            False,
        ),
        (
            _view("a", "a", "c", "b", "kn", "unranked", "owner_entered"),
            "counterpart_changed",
            ACTION_REVIEW,
            False,
            True,
            False,
        ),
        (
            _view("a", "a", "c", "b", "kn", "third_party", "third_party"),
            "counterpart_changed",
            ACTION_REVIEW,
            False,
            True,
            False,
        ),
        (
            _view("a", "a", "c", "b", "counterpart", "unranked", "owner_entered"),
            "counterpart_changed",
            ACTION_CLAIM,
            False,
            True,
            False,
        ),
        (_view("a", "b", "c", "c", "kn"), "both_changed", ACTION_NONE, True, False, False),
        (
            _view("a", "b", "c", None, "kn", "first_party", "third_party"),
            "both_changed",
            ACTION_CLAIM,
            False,
            True,
            False,
        ),
    ],
)
def test_each_three_way_fixture_uses_its_declared_action(
    view: FieldView, state: str, action: str, echo: bool, claimed: bool, write: bool
) -> None:
    decision = decide(view)
    assert decision.state == state
    assert decision.action == action
    assert decision.echo is echo
    assert (decision.claim is not None) is claimed
    assert decision.write is write
    if decision.claim is not None:
        assert decision.claim.source_rank == view.claim_rank


def test_an_unknown_rank_is_refused() -> None:
    with pytest.raises(ValueError, match="source rank"):
        decide(_view("a", "a", "c", None, "kn", "owner", "first_party"))
