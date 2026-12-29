"""Lifecycle operations over deterministic records and review evidence."""

from pathlib import Path

import pytest

from kn.identity.events import event
from kn.identity.journal import Journal
from kn.identity.model import Merge, Payload, Reclassify, Restore, Split
from tests.identity.fixtures import NOW, A, B, C, D, E, history


def test_resolve_uses_flat_redirects_and_history_follows_successors(tmp_path: Path) -> None:
    from kn.identity.queries import inspect

    journal = Journal(tmp_path)
    for item in history()[:17]:
        journal.append(item)
    assert inspect(journal, "resolve", A)["successors"] == [D, E]
    result = inspect(journal, "history", A)
    assert [row["payload"]["kind"] for row in result["events"]][-3:] == [
        "merged",
        "merged",
        "split",
    ]


@pytest.mark.parametrize(
    "change",
    [
        Merge(kn_id=B, survivor=A),
        Split(kn_id=A, successors=(B, C)),
        Restore(kn_id=A),
        Reclassify(kn_id=A, added="core.manufacturer"),
    ],
    ids=lambda change: change.kind,
)
def test_only_a_review_decision_changes_an_identity(change: Payload) -> None:
    with pytest.raises(ValueError, match="requires a decision reference"):
        event(
            change,
            previous=None,
            occurred_at=NOW,
            actor="engine:fixture",
            reason="Fixture",
            evidence="archive:fixture",
        )
