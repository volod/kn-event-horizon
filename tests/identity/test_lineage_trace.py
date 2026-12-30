"""A late version and the field that only it states newest, traced through facts to archives."""

from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

import pytest

from kn.evidence.ranking import Audience
from kn.evidence.records import Record
from kn.identity.journal import Journal
from kn.identity.lineage import lineage
from kn.identity.model import Assignment, ChangeSet, FieldChange, Merge, SourceKey, Split, Unlink
from tests.identity.lineage_fixtures import S1, S2, X2, MemoryRows, append, facts, mint_object
from tests.identity.test_lineage import assert_complete
from tests.identity.tracking_fixtures import (
    FRAGMENT,
    PACKAGE,
    PRICE,
    RECORD,
    T0,
    MemoryClaims,
    delivery,
    link_existing,
    linked_journal,
    package,
    price,
    track,
)
from tests.sample_keys import archive_id

NO_RIGHTS = Audience(rights=frozenset())


@dataclass(frozen=True)
class Tracked:
    journal: Journal
    kn_id: str
    claims: MemoryClaims
    rows: tuple[Record, ...]
    outcomes: tuple[str, ...]


@pytest.fixture
def late(tmp_path: Path) -> Tracked:
    """Version 3 omits the package, which the late version 2 changes. Version 3 is seen again."""
    journal, kn_id = linked_journal(tmp_path)
    claims = MemoryClaims()
    tracked = [
        track(journal, claims, item)
        for item in (
            delivery(price("1.20"), package("SOT-23"), fetch=1, ordering="version", version="1"),
            delivery(price("1.30"), fetch=2, ordering="version", version="3"),
            delivery(price("1.25"), package("SOT-89"), fetch=3, ordering="version", version="2"),
            delivery(price("1.30"), fetch=4, ordering="version", version="3"),
        )
    ]
    rows = tuple(row for _, written, _ in tracked for row in written)
    return Tracked(journal, kn_id, claims, rows, tuple(item.outcome for item, _, _ in tracked))


def _versions(journal: Journal) -> dict[str, str]:
    state = journal.state()
    return {state.versions[key].version: key for key in state.record_versions[RECORD.record_id]}


def test_a_late_version_is_current_only_for_the_field_that_the_newer_one_omits(
    late: Tracked,
) -> None:
    assert late.outcomes == ("current", "current", "history", "seen")
    current = late.claims.current()
    versions = _versions(late.journal)
    assert {field: claim.source_version_id for field, claim in current.items()} == {
        PRICE: versions["3"],
        PACKAGE: versions["2"],
    }
    made = [item for item in late.claims.claims.values() if item.source_version_id == versions["2"]]
    assert sorted(item.field_id for item in made) == [PACKAGE, PRICE]


def test_the_selected_facts_trace_to_their_archives_and_keep_the_late_version(
    late: Tracked,
) -> None:
    rows = MemoryRows((*late.rows, *facts(late.journal, late.claims)))
    result = lineage(late.journal.state(), rows, late.kn_id)
    assert_complete(result)
    current = late.claims.current()
    internal = [fact for fact in result["facts"] if fact["audience"] == "internal"]
    assert {fact["field_id"]: fact["claim_key"] for fact in internal} == {
        field: claim.key for field, claim in current.items()
    }
    (record,) = (item for item in result["records"] if item["record_id"] == RECORD.record_id)
    versions = {item["version"]: item for item in record["versions"]}
    changes = {item["field_id"]: item["change"] for item in versions["2"]["change_set"]["changes"]}
    assert changes == {PRICE: "changed", PACKAGE: "changed"}
    assert versions["2"]["archive_record_id"] == archive_id("warc:3")
    assert [item["archive_record_id"] for item in versions["3"]["sightings"]] == [
        archive_id("warc:4")
    ]
    assert [row["claim_key"] for row in result["confirmations"]] == [current[PRICE].key]
    assert record["last_seen"] == "2026-04-01T12:00:00Z"


def test_a_claim_that_empties_a_late_value_traces_to_both_versions(tmp_path: Path) -> None:
    """Version 2 empties the package. The late version 1 brings the value that it emptied."""
    journal, kn_id = linked_journal(tmp_path)
    claims = MemoryClaims()
    conditions = {"note": "restricted remark"}
    empty = package(None).model_copy(update={"conditions": conditions})
    newer = delivery(price("1"), empty, fetch=1, ordering="version", version="2")
    track(journal, claims, newer)
    late = delivery(package("SOT-23"), fetch=2, ordering="version", version="1")
    _, rows, _ = track(journal, claims, late)
    result = lineage(
        journal.state(), MemoryRows((*rows, *facts(journal, claims))), kn_id, field_id=PACKAGE
    )
    assert_complete(result)
    versions = _versions(journal)
    assert {row["change_kind"]: row["source_version_id"] for row in result["claims"]} == {
        "added": versions["1"],
        "emptied": versions["2"],
    }
    (record,) = result["records"]
    (change,) = (
        change
        for version in record["versions"]
        if version["version_id"] == versions["1"]
        for change in version["change_set"]["changes"]
    )
    assert change["restated_by"] == [versions["2"]]
    # What the version leaves empty shows only through its claims, which have rights.
    restricted = lineage(journal.state(), MemoryRows(rows), kn_id, audience=NO_RIGHTS)
    assert restricted["claims"] == [] and "restricted remark" not in str(restricted)


def _split_parent(journal: Journal, kn_id: str) -> None:
    for successor in (S1, S2):
        mint_object(journal, successor, SourceKey(source="fixture:split", key=successor))
    owned = journal.state().owned(kn_id)
    assignments = tuple(Assignment(item_id=key, successor=S1) for key in owned)
    split = Split(kn_id=kn_id, successors=(S1, S2), assignments=assignments)
    append(journal, split, T0 + timedelta(hours=5), "decision:fixture-split")


@pytest.mark.parametrize("replace_link", [False, True], ids=["original-link", "replacement-link"])
def test_a_fragment_claim_follows_its_parent_link_to_one_split_successor(
    tmp_path: Path, replace_link: bool
) -> None:
    journal, kn_id = linked_journal(tmp_path)
    claims = MemoryClaims()
    _, parent_rows, _ = track(journal, claims, delivery(package("SOT-23"), fetch=1))
    item = delivery(price("0.90"), fetch=2, record=FRAGMENT, parent=RECORD)
    _, (fragment,), _ = track(journal, claims, item)
    (parent_link_id,) = journal.state().owned(kn_id)
    if replace_link:
        append(journal, Unlink(kn_id=kn_id, record=RECORD), T0 + timedelta(hours=3))
        link_existing(journal, RECORD, kn_id)
    _split_parent(journal, kn_id)

    reopened = Journal(tmp_path)
    state = reopened.state()
    parent = state.link_owner(RECORD)
    assert parent == S1
    rows = MemoryRows((*parent_rows, fragment, *facts(reopened, claims)))
    first = lineage(state, rows, S1, field_id=PRICE)
    second = lineage(state, rows, S2, field_id=PRICE)
    assert_complete(first)
    assert_complete(second)
    assert [row["claim_key"] for row in first["claims"]] == [fragment.key]
    assert [row["claim_key"] for row in first["facts"]] == [fragment.key]
    (source,) = (row for row in first["records"] if row["record_id"] == FRAGMENT.record_id)
    assert source["versions"][0]["parent_link_id"] == parent_link_id
    assert parent_link_id in {link["link_id"] for link in first["links"]}
    assert second["claims"] == second["facts"] == []
    restricted = lineage(state, rows, S1, audience=NO_RIGHTS)
    assert restricted["claims"] == restricted["gaps"] == []
    assert restricted["withheld"]["claims"] == 2


@pytest.mark.parametrize("old_successor", [S1, X2], ids=["relink", "relink-then-merge"])
def test_a_parent_relink_takes_later_fragment_claims_to_the_new_object(
    tmp_path: Path, old_successor: str
) -> None:
    journal, kn_id = linked_journal(tmp_path)
    claims = MemoryClaims()
    original = delivery(price("0.90"), fetch=1, record=FRAGMENT, parent=RECORD)
    old, (first,), _ = track(journal, claims, original)
    _split_parent(journal, kn_id)
    append(journal, Unlink(kn_id=S1, record=RECORD), T0 + timedelta(hours=6))
    link_existing(journal, RECORD, S2)
    later = delivery(price("0.87"), fetch=7, record=FRAGMENT, parent=RECORD)
    new, (second,), _ = track(journal, claims, later)
    assert old.kn_id == kn_id and new.kn_id == S2
    assert second.supersedes == first.key
    if old_successor != S1:
        mint_object(journal, old_successor, SourceKey(source="fixture:merge", key=old_successor))
        append(
            journal,
            Merge(kn_id=S1, survivor=old_successor),
            T0 + timedelta(hours=8),
            "decision:fixture-merge",
        )

    reopened = Journal(tmp_path)
    state = reopened.state()
    rows = MemoryRows((first, second, *facts(reopened, claims)))
    for successor, claim in ((old_successor, first), (S2, second)):
        result = lineage(state, rows, successor)
        assert_complete(result)
        assert [row["claim_key"] for row in result["claims"]] == [claim.key]
    assert lineage(state, rows, old_successor)["facts"] == []
    assert [row["claim_key"] for row in lineage(state, rows, S2)["facts"]] == [second.key]

    original_bytes = reopened.path.read_bytes()
    restored = MemoryClaims()
    assert track(reopened, restored, original.model_copy(update={"parent": None}))[0] == old
    assert track(reopened, restored, later)[0] == new
    assert restored.claims == claims.claims
    assert reopened.path.read_bytes() == original_bytes


def test_a_fragment_claim_with_no_recorded_parent_is_a_gap(tmp_path: Path) -> None:
    journal, kn_id = linked_journal(tmp_path)
    claims = MemoryClaims()
    item = delivery(price("0.90"), fetch=1, record=FRAGMENT, parent=RECORD)
    version = item.version_payload()
    version_id = append(journal, version, item.fetched_at)
    (field,) = version.field_hashes
    change = FieldChange(field_id=PRICE, change="added", current_hash=field.digest)
    append(journal, ChangeSet(version_id=version_id, changes=(change,)), item.fetched_at)
    original = journal.path.read_bytes()
    _, (fragment,), _ = track(Journal(tmp_path), claims, item)
    assert journal.path.read_bytes() == original
    assert b"parent_link_id" not in original
    _split_parent(journal, kn_id)
    assert journal.path.read_bytes().startswith(original)

    state = Journal(tmp_path).state()
    rows = MemoryRows((fragment, *facts(journal, claims)))
    for successor in (S1, S2):
        found = lineage(state, rows, successor)
        assert found["claims"] == found["facts"] == []
        assert found["gaps"] == [{"kind": "claim_successor_missing", "reference": fragment.key}]
    assert lineage(state, rows, S1, audience=Audience(rights=frozenset()))["gaps"] == []
