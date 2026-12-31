"""Each identity change by a review leaves the facts, reviews and values that a rebuild gives.

These are the cells of the effects table in the specification that need claims. The bindings, plans
and imports of the same changes are in `test_identity_bindings.py`.
"""

import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import Connection

from kn.contracts.registry import registered_contracts
from kn.evidence import fact_store
from kn.evidence.read import claims
from kn.evidence.store import evidence_tables
from kn.evidence.values import TextValue
from kn.identity import lifecycle, store
from kn.identity.events import Event
from kn.identity.journal import Journal
from kn.identity.lifecycle_reviews import Change, ReviewDetails
from kn.identity.matching import ingest
from kn.identity.matching.observe import Observation, Reading
from kn.identity.model import Assignment, Merge, Reclassify, Restore, Retire, Split
from kn.identity.profiles import load_profiles
from kn.quality.project_root import discover_project_root
from kn.review import settle
from kn.review.facts import refresh
from kn.review.operator import listing
from kn.review.queue import items
from kn.review.queue_store import submit
from kn.review.targets import ContractResolver
from tests.integration.stated_records import organization, part, stated
from tests.integration.stated_source import (
    CONTRACT,
    Record,
    StatedSource,
    delivery,
    evidence_rows,
    object_record,
    ready_source,
)
from tests.integration.stated_source import settle as fire_checks
from tests.integration.test_identity_lifecycle import REVIEWER
from tests.integration.test_review_queue import ACTOR, request
from tests.interchange.builders import ORG, PART
from tests.sample_keys import archive_id

TWIN, THIRD, UNNAMED = (f"kn:019b76da-a800-7000-8000-0000000000{end}" for end in ("b1", "b2", "b3"))
AT = datetime(2026, 4, 1, tzinfo=UTC)
DECIDED = datetime(2026, 3, 4, tzinfo=UTC)
EARLY, FIRST, SECOND, LAST = (f"2026-03-0{day}T00:00:00Z" for day in (1, 2, 3, 5))
NAME = "organization.name"
type Step = Callable[[StatedSource], object]
type Changing = Callable[[StatedSource], Change]


@pytest.fixture
def source(
    seeded_connection: Connection, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> StatedSource:
    return ready_source(seeded_connection, monkeypatch, tmp_path, complete=False)


def _named(kn_id: str, name: str, at: str) -> Record:
    fields = [stated(NAME, name, at=at, claim=kn_id)]
    return {**organization(CONTRACT), "kn_id": kn_id, "fields": fields}


def _change(source: StatedSource, value: Change, request_id: str = "change") -> Event:
    details = ReviewDetails(
        request_id=request_id, performed_at=AT, reason="Fixture", evidence="archive:r"
    )
    journal = Journal(source.data)
    return lifecycle.submit(
        source.connection, journal, value, details, lambda: REVIEWER, lambda: AT
    )


def _merge(_source: StatedSource) -> Change:
    return Merge(kn_id=TWIN, survivor=ORG)


def _split(source: StatedSource) -> Change:
    owned = Journal(source.data).state().owned(ORG)
    given = tuple(Assignment(item_id=key, successor=TWIN) for key in owned)
    return Split(kn_id=ORG, successors=(TWIN, THIRD), assignments=given)


def _reclassify(_source: StatedSource) -> Change:
    return Reclassify(kn_id=ORG, added="core.manufacturer", ended="core.organization")


def _retire(_source: StatedSource) -> Change:
    return Retire(kn_id=ORG)


def _restore(source: StatedSource) -> Change:
    _change(source, Retire(kn_id=ORG), "retire")
    return Restore(kn_id=ORG)


def _decide(source: StatedSource) -> None:
    """A person accepts the name Alpha while the source also states Alpha Two for the object."""
    _second_name(source)
    connection, journal = source.connection, Journal(source.data)
    resolver = ContractResolver.registered(registered_contracts())
    found = items(connection, resolver, journal).values()
    (item,) = (value for value in found if len(value.candidates) == 2)
    (chosen,) = (
        claim.key
        for claim in claims(connection, evidence_tables())
        if isinstance(claim.value, TextValue) and claim.value.text == "Alpha"
    )
    review = request(item, chosen, at=DECIDED)
    submit(connection, source.data, "fixture", resolver, review, lambda: ACTOR, lambda: DECIDED)
    refresh(connection, journal, registered_contracts())


def _second_name(source: StatedSource) -> None:
    source.load(_named(ORG, "Alpha Two", FIRST), key="b")


def _late_claim(source: StatedSource) -> None:
    source.load(_named(ORG, "Alpha Before", EARLY), key="late")


def _direct_record(source: StatedSource) -> None:
    """The record that the object's own link names, so its version names no parent link."""
    given = delivery(_named(ORG, "Alpha Direct", SECOND), "direct", archive_id("direct"), own=False)
    source.deliver(given.model_copy(update={"record": given.parent, "parent": None}))


def _part_of_twin(source: StatedSource) -> None:
    """Two records name different makers of one part. The merge makes them one, without a conflict."""
    for maker in (TWIN, ORG):
        fields = [stated("part.manufacturer", maker, at=FIRST, claim=maker)]
        source.load({**part(CONTRACT, PART, "LM358DR"), "fields": fields}, key=f"part-{maker}")


def _decide_beside_an_unnamed(source: StatedSource) -> None:
    _decide(source)
    fields = [stated("organization.country", "GB", at=FIRST, claim=UNNAMED)]
    source.load({**organization(CONTRACT), "kn_id": UNNAMED, "fields": fields})


def _merge_into_unnamed(_source: StatedSource) -> Change:
    return Merge(kn_id=ORG, survivor=UNNAMED)


def _nothing(_source: StatedSource) -> None:
    return None


@dataclass(frozen=True)
class Case:
    change: Changing
    # The current name of the first object or of its one successor after the change.
    name: str
    # The open questions. A decision answers a question of the same claims, also about a successor.
    asked: list[tuple[str, ...]]
    before: Step = _nothing
    # The objects whose records the next fetch states. `retired-record-loads` owns the records of
    # an object that was retired.
    later: tuple[str, ...] = (ORG, TWIN)


CONFLICT = "conflict"
LIVE = (TWIN, THIRD)
BOTH = ("Alpha", "Beta")
# Nobody has compared the third name with the two decided ones.
THREE = ("Alpha", "Alpha Two", "Beta")
CASES = {
    "merge": Case(_merge, CONFLICT, [BOTH]),
    "merge_after_a_late_claim": Case(
        _merge, CONFLICT, [("Alpha", "Alpha Before", "Beta")], _late_claim
    ),
    "merge_after_a_decision": Case(_merge, "Alpha", [THREE], _decide),
    # The survivor gets the decided claims and no other one, so the same question is not asked again.
    "merge_into_an_unnamed_object_after_a_decision": Case(
        _merge_into_unnamed, "Alpha", [], _decide_beside_an_unnamed, LIVE
    ),
    "merge_of_a_named_value": Case(_merge, CONFLICT, [BOTH], _part_of_twin),
    "split": Case(_split, CONFLICT, [BOTH]),
    "split_after_a_decision": Case(_split, "Alpha", [THREE], _decide),
    "split_without_a_parent_link": Case(
        _split, CONFLICT, [("Alpha", "Alpha Direct", "Beta"), BOTH], _direct_record
    ),
    "reclassify": Case(_reclassify, "Alpha", []),
    "reclassify_with_an_open_question": Case(
        _reclassify, CONFLICT, [("Alpha", "Alpha Two")], _second_name
    ),
    "reclassify_after_a_decision": Case(_reclassify, "Alpha", [], _decide),
    "retire": Case(_retire, "Alpha", [], later=LIVE),
    "retire_after_a_decision": Case(_retire, "Alpha", [], _decide, LIVE),
    "restore": Case(_restore, "Alpha", [], later=LIVE),
    "restore_after_a_decision": Case(_restore, "Alpha", [], _decide, LIVE),
}


def _current(source: StatedSource) -> dict[str, str]:
    """The current name of each object, or why it has none."""
    rows = evidence_rows(source.connection)
    texts = {row["claim_key"]: row["value_text"] for row in rows["claims"]}
    return {
        str(row["kn_id"]): str(texts.get(row["claim_key"], row["unresolved_reason"]))
        for row in rows["canonical_facts"]
        if row["field_id"] == NAME and row["knowledge_to"] is None
    }


@pytest.fixture
def loaded(source: StatedSource) -> StatedSource:
    for kn_id, name in ((ORG, "Alpha"), (TWIN, "Beta"), (THIRD, "Gamma")):
        source.load(_named(kn_id, name, FIRST))
    return source


def _asked(source: StatedSource) -> list[tuple[object, ...]]:
    """The candidates of each question that the queue shows as open, by name."""
    resolver = ContractResolver.registered(registered_contracts())
    texts = {
        row["claim_key"]: row["value_text"] for row in evidence_rows(source.connection)["claims"]
    }
    listed = listing(source.connection, source.data, resolver)["items"]
    assert isinstance(listed, list)
    return sorted(
        tuple(sorted(str(texts[key]) for key in item["candidates"]))
        for item in listed
        if item["state"] == "open"
    )


@pytest.mark.parametrize("name", CASES)
def test_a_change_leaves_what_a_rebuild_gives(loaded: StatedSource, name: str) -> None:
    case = CASES[name]
    case.before(loaded)
    _change(loaded, case.change(loaded))
    (owner,) = Journal(loaded.data).state().resolve(ORG)[:1]
    names = _current(loaded)
    assert (names[owner], names[THIRD]) == (case.name, "Gamma")
    assert _asked(loaded) == case.asked
    loaded.rebuilds_give(evidence_rows(loaded.connection))
    # One fetch states a name of both objects.
    later = [_named(kn_id, f"Later {kn_id[-2:]}", LAST) for kn_id in case.later]
    assert loaded.load(*later) == len(later)
    loaded.rebuilds_give(evidence_rows(loaded.connection))


def test_a_merge_of_more_facts_than_one_statement_names_leaves_what_a_rebuild_gives(
    loaded: StatedSource, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One object has an answered question and the other an open one, which the merge replaces."""
    _decide(loaded)
    loaded.load(_named(TWIN, "Beta Two", FIRST), key="b")
    assert _asked(loaded) == [("Beta", "Beta Two")]
    monkeypatch.setattr(fact_store, "LOOKUP_BATCH", 1)
    _change(loaded, _merge(loaded))
    assert _asked(loaded) == [("Alpha", "Alpha Two", "Beta", "Beta Two")]
    loaded.rebuilds_give(evidence_rows(loaded.connection))


def _choose(source: StatedSource, successor: str) -> None:
    """A person links the record of the split object, as `kn review decide` does."""
    connection, journal = source.connection, Journal(source.data)
    reading = Reading(field_id=NAME, value="Alpha")
    incoming = Observation(
        record=object_record(ORG), version="1", observed_at=AT, attributes=(reading,)
    )
    profile = load_profiles(discover_project_root())["core.organization"]
    ingest.submit(connection, journal, profile, incoming, actor="fixture", evidence="archive:r")
    resolver = ContractResolver.registered(registered_contracts())
    (item,) = (
        found
        for found in items(connection, resolver, journal).values()
        if found.kind.startswith("identity_")
    )
    review = request(item, successor, at=AT)
    submit(connection, source.data, "fixture", resolver, review, lambda: ACTOR, lambda: AT)
    refresh(connection, journal, registered_contracts())


@pytest.mark.parametrize("stated_at", [EARLY, FIRST, SECOND])
def test_the_successor_that_a_person_chooses_gets_the_earlier_claims(
    source: StatedSource, stated_at: str
) -> None:
    """A retirement closed the link of the record, so the split could give it to nobody."""
    for kn_id, name, at in (
        (ORG, "Alpha", stated_at),
        (TWIN, "Beta", FIRST),
        (THIRD, "Gamma", FIRST),
    ):
        source.load(_named(kn_id, name, at))
    _change(source, _restore(source), "restore")
    _change(source, _split(source), "split")
    names = {TWIN: "Beta", THIRD: "Gamma"}
    assert {key: _current(source)[key] for key in LIVE} == names
    _choose(source, TWIN)
    chosen = _current(source)
    assert {key: chosen[key] for key in LIVE} == {**names, TWIN: CONFLICT}
    source.rebuilds_give(evidence_rows(source.connection))
    _change(source, Retire(kn_id=TWIN), "retire-chosen")
    assert _current(source) == chosen, "a retirement moves no claim"
    source.rebuilds_give(evidence_rows(source.connection))
    assert source.load(_named(THIRD, "Later", LAST)) == 1


@pytest.mark.parametrize("change", [_merge, _split])
def test_an_interrupted_change_leaves_the_old_data_and_the_next_write_finishes_it(
    loaded: StatedSource, monkeypatch: pytest.MonkeyPatch, change: Changing
) -> None:
    old, value = evidence_rows(loaded.connection), change(loaded)
    fire_checks(loaded.connection)

    def stop(*_args: object) -> None:
        settle_facts(*_args)
        raise RuntimeError("stopped")

    settle_facts = settle.settle_facts
    with monkeypatch.context() as patched:
        patched.setattr(settle, "settle_facts", stop)
        with pytest.raises(RuntimeError, match="stopped"), loaded.connection.begin_nested():
            _change(loaded, value)
    assert evidence_rows(loaded.connection) == old
    store.apply(loaded.connection, Journal(loaded.data), lambda _locked: None)
    settled = evidence_rows(loaded.connection)
    assert settled["canonical_facts"] != old["canonical_facts"]
    _change(loaded, value)
    assert evidence_rows(loaded.connection) == settled, "a repeated request changes nothing"
    loaded.rebuilds_give(settled)


READ_SCHEMAS = "('evidence', 'review')"
# Rows of each page, so that every table looks large whatever ANALYZE or autovacuum left.
DENSE = 1_000_000
UNRELATED = (10, 60)


def _evidence_reads(connection: Connection) -> Counter[str]:
    """The live rows that this transaction read, by table.

    A count of index entries also holds rows that earlier tests rolled back, and it depends on the
    plan whether a scan returns those.
    """
    query = (
        "SELECT relname, seq_tup_read + coalesce(idx_tup_fetch, 0) FROM pg_stat_xact_all_tables "
        f"WHERE schemaname IN {READ_SCHEMAS}"
    )
    return Counter({name: count for name, count in connection.exec_driver_sql(query)})


def _plan_as_large(connection: Connection) -> None:
    """In an almost empty table a scan of a whole index costs as little as a lookup."""
    connection.exec_driver_sql("SET LOCAL enable_seqscan = off")
    connection.exec_driver_sql(
        f"UPDATE pg_class SET reltuples = {DENSE}, relpages = 1 FROM pg_namespace AS n "
        f"WHERE n.oid = relnamespace AND n.nspname IN {READ_SCHEMAS} AND relkind = 'r'"
    )


@pytest.mark.parametrize("analyzed", [(), (0,), (1,), (0, 1)])
def test_a_merge_reads_only_what_the_two_objects_touch(
    loaded: StatedSource, analyzed: tuple[int, ...]
) -> None:
    """The order of a join can add a row or two. A read of every row adds each unrelated object."""
    connection, journal = loaded.connection, Journal(loaded.data)
    work = []
    for number, unrelated in enumerate(UNRELATED):
        ids = [f"kn:019b76da-a800-7000-8{number + 1:03x}-{i:012x}" for i in range(unrelated + 2)]
        loaded.load(*(_named(kn_id, f"Name {kn_id[-4:]}", FIRST) for kn_id in ids))
        if number in analyzed:
            for table in evidence_tables().values():
                connection.exec_driver_sql(f"ANALYZE {table.fullname}")
        _plan_as_large(connection)
        statements: Counter[str] = Counter()

        def count(*args: object, seen: Counter[str] = statements) -> None:
            # The number of a savepoint differs at each run.
            seen[re.sub(r"sa_savepoint_\d+", "sa_savepoint", str(args[2]))] += 1

        before = _evidence_reads(connection)
        sa.event.listen(connection, "before_cursor_execute", count)
        _change(loaded, Merge(kn_id=ids[0], survivor=ids[1]), f"merge-{number}")
        sa.event.remove(connection, "before_cursor_execute", count)
        work.append((statements, _evidence_reads(connection) - before))
    assert journal.state().resolve(ids[0]) == (ids[1],)
    (few, reads), (many, more) = work
    assert few == many
    grown = more - reads
    assert max(grown.values(), default=0) < UNRELATED[1] - UNRELATED[0], grown
    # With many facts PostgreSQL joins a query inside a statement by a scan of the whole table.
    assert not [text for text in many if "evidence." in text and "(SELECT" in text]
