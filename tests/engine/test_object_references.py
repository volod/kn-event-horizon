"""The object that a source record named at a journal position."""

from datetime import timedelta
from pathlib import Path

from kn.engine.references import stated_object
from kn.evidence.values import ObjectValue
from kn.identity.events import event
from kn.identity.journal import Journal
from kn.identity.model import Payload, Retire, SourceKey, Unlink
from kn.identity.tracking.delivery import Statement
from tests.identity.tracking_fixtures import (
    RECORD,
    SOURCE,
    T0,
    MemoryClaims,
    delivery,
    link,
    link_existing,
    linked_journal,
    merge,
    track,
)

THING = SourceKey(source=SOURCE, key="ORGANIZATION-7")
TWIN = SourceKey(source=SOURCE, key="ORGANIZATION-8")


def _append(journal: Journal, payload: Payload) -> None:
    with journal.locked() as locked:
        locked.append(
            event(
                payload,
                previous=locked.head,
                occurred_at=T0 + timedelta(days=2),
                actor="local:reviewer",
                reason="Fixture",
                evidence="archive:fixture",
                decision_ref="identity-review:fixture",
            )
        )


def _next(journal: Journal) -> int:
    return len(journal.state().events) + 1


def test_a_merge_changes_the_object_only_after_its_position(tmp_path: Path) -> None:
    journal = Journal(tmp_path)
    assert stated_object(journal.state(), THING, None) is None
    first, survivor = link(journal, THING), link(journal, TWIN)
    before = _next(journal)
    merge(journal, first, survivor)
    state = journal.state()
    assert stated_object(state, THING, before) == first
    assert stated_object(state, THING, None) == survivor


def test_a_retired_object_is_known_and_an_unlinked_record_names_none(tmp_path: Path) -> None:
    journal = Journal(tmp_path)
    retired, unlinked = link(journal, THING), link(journal, TWIN)
    before = _next(journal)
    _append(journal, Retire(kn_id=retired))
    _append(journal, Unlink(record=TWIN, kn_id=unlinked))
    state = journal.state()
    assert stated_object(state, THING, None) == retired
    assert stated_object(state, TWIN, None) is None
    assert stated_object(state, TWIN, before) == unlinked
    other = link(journal, SourceKey(source=SOURCE, key="ORGANIZATION-9"))
    link_existing(journal, TWIN, other)
    assert stated_object(journal.state(), TWIN, None) == other


def test_a_record_linked_after_the_position_names_its_first_object(tmp_path: Path) -> None:
    """An import that stopped can have a version older than the identity that its value names."""
    journal = Journal(tmp_path)
    link(journal, RECORD)
    before = _next(journal)
    first, survivor = link(journal, THING), link(journal, TWIN)
    assert stated_object(journal.state(), THING, before) == first
    merge(journal, first, survivor)
    assert stated_object(journal.state(), THING, before) == first


def test_a_claim_holds_the_local_object_and_its_version_the_stated_one(tmp_path: Path) -> None:
    journal, _ = linked_journal(tmp_path)
    foreign, local = (f"kn:019b76da-a800-7000-8000-{number:012d}" for number in (1, 2))
    plain = Statement(field_id="offer.supplier", value=ObjectValue(kn_id=foreign), locator="/s")
    resolved = plain.model_copy(update={"resolved": ObjectValue(kn_id=local)})
    assert resolved.digest == plain.digest
    claims = MemoryClaims()
    _, _, written = track(journal, claims, delivery(resolved, fetch=1))
    assert written == 1
    (claim,) = claims.claims.values()
    assert claim.value == ObjectValue(kn_id=local)
