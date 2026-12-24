"""Corroboration counts independent origins, not distinct source IDs."""

from datetime import datetime, timedelta
from itertools import permutations

import pytest

from kn.evidence.model import Claim
from kn.evidence.origins import Origins, OriginSnapshot
from kn.evidence.projection import history
from kn.evidence.ranking import Context
from kn.evidence.selection import Subject
from tests.evidence.selection_fixtures import (
    AGGREGATOR,
    AGGREGATOR_TWO,
    MAKER,
    MAKER_TWO,
    OWNER,
    RANKS,
    T0,
    choose,
    policy,
    reviewed,
    stated,
)

LATER = T0 + timedelta(days=1)
GROUP = "origin:wire-report"
STEP = timedelta(hours=1)


def curated(source: str, cited: str, value: str, **changes: object) -> Claim:
    """A curated row that cites `cited` while keeping its own source ID."""
    item = stated(source, value, **changes)
    evidence = item.evidence.model_copy(update={"curator": "analyst", "cited_source_id": cited})
    return item.model_copy(update={"evidence": evidence})


def grouped(*claims: Claim, group: str = GROUP, at: datetime = T0) -> Context:
    assigned = {claim.key: group for claim in claims}
    recorded = {claim.key: at for claim in claims}
    return Context(ranks=RANKS, origins=Origins(assigned=assigned, recorded=recorded))


def copies() -> tuple[Claim, Claim]:
    return (
        stated(AGGREGATOR, "1250", evidence_class="secondary"),
        stated(AGGREGATOR_TWO, "1250", evidence_class="secondary"),
    )


def test_syndicated_copies_under_different_source_ids_stay_unreviewed() -> None:
    first, second = copies()
    selection = choose([first, second], context=grouped(first, second))
    assert selection is not None
    assert selection.fact.claim_key in {first.key, second.key}
    assert selection.fact.verification_state == "unreviewed"
    assert selection.fact.outcome == "filled"


def test_curated_rows_citing_one_source_stay_unreviewed() -> None:
    first = curated(OWNER, MAKER, "1250", record="a")
    second = curated(AGGREGATOR, MAKER, "1250", record="b")
    selection = choose([first, second, stated(MAKER, "1250")])
    assert selection is not None
    assert selection.fact.verification_state == "unreviewed"
    assert selection.fact.winner_criteria.source_id == MAKER


def test_two_independent_origins_corroborate() -> None:
    first, second = copies()
    independent = stated(MAKER, "1250")
    copies_only = choose([first, second], context=grouped(first, second))
    selection = choose([first, second, independent], context=grouped(first, second))
    assert copies_only is not None and copies_only.fact.verification_state == "unreviewed"
    assert selection is not None
    assert selection.fact.claim_key == independent.key
    assert selection.fact.verification_state == "corroborated"


def test_ungrouped_distinct_sources_still_corroborate() -> None:
    first, second = copies()
    selection = choose([first, second])
    assert selection is not None
    assert selection.fact.verification_state == "corroborated"


def test_a_reviewed_claim_stays_verified_when_copies_share_its_origin() -> None:
    first, second = copies()
    context = grouped(first, second)
    context = Context(
        ranks=context.ranks,
        reviews=reviewed(selected={first.key: LATER}).reviews,
        origins=context.origins,
    )
    selection = choose([first, second], context=context)
    assert selection is not None
    assert selection.fact.claim_key == first.key
    assert selection.fact.verification_state == "verified"


def test_copy_verification_is_independent_of_arrival_order() -> None:
    first, second = copies()
    independent = stated(MAKER_TWO, "1250")
    context = grouped(first, second)
    states = set()
    for order in permutations([first, second, independent]):
        selection = choose(list(order), context=context)
        assert selection is not None
        states.add((selection.fact.claim_key, selection.fact.verification_state))
    assert states == {(independent.key, "corroborated")}


def test_ranking_still_uses_source_ids_when_origins_are_grouped() -> None:
    copy = stated(AGGREGATOR, "1300", evidence_class="secondary")
    other = stated(AGGREGATOR_TWO, "1300", evidence_class="secondary")
    maker = stated(MAKER, "1250")
    selection = choose([copy, other, maker], context=grouped(copy, other))
    assert selection is not None
    assert selection.fact.claim_key == maker.key
    assert selection.fact.deciding_criterion == "source_rank"
    assert selection.fact.verification_state == "unreviewed"
    older = stated(AGGREGATOR, "1300", evidence_class="secondary", valid=T0 - timedelta(days=30))
    newer = stated(AGGREGATOR_TWO, "1250", evidence_class="secondary", valid=T0 - timedelta(days=1))
    conflicted = choose([older, newer], context=grouped(older, newer))
    assert conflicted is not None
    assert conflicted.fact.unresolved_reason == "conflict"
    assert conflicted.fact.deciding_criterion == "tie"


def test_an_origin_group_recorded_later_does_not_rewrite_earlier_versions() -> None:
    first = stated(AGGREGATOR, "1250", evidence_class="secondary", at=T0)
    second = stated(AGGREGATOR_TWO, "1250", evidence_class="secondary", at=T0 + STEP)
    grouped_at = T0 + 2 * STEP
    origins = Origins(
        assigned={first.key: GROUP, second.key: GROUP},
        recorded={first.key: grouped_at, second.key: grouped_at},
        snapshots=(OriginSnapshot(at=grouped_at, assigned={first.key: GROUP, second.key: GROUP}),),
    )
    versions = history(
        Subject.of(first),
        [first, second],
        policy(),
        Context(ranks=RANKS, origins=origins),
    )
    assert versions[0].fact.verification_state == "unreviewed"
    assert versions[1].fact.verification_state == "corroborated"
    assert versions[1].fact.knowledge_to == grouped_at
    assert versions[2].fact.verification_state == "unreviewed"
    assert versions[2].fact.knowledge_to is None


def test_an_unknown_origin_assignment_does_not_change_selection() -> None:
    maker = stated(MAKER, "1250")
    other = stated(MAKER_TWO, "1250")
    context = Context(
        ranks=RANKS,
        origins=Origins(assigned={"0" * 64: GROUP}, recorded={"0" * 64: T0}),
    )
    selection = choose([maker, other], context=context)
    assert selection is not None
    assert selection.fact.verification_state == "corroborated"


def test_an_empty_origin_group_id_is_refused() -> None:
    with pytest.raises(ValueError, match="origin group"):
        Origins(assigned={"a" * 64: ""}, recorded={"a" * 64: T0})


def test_origin_groups_survive_a_repeated_selection() -> None:
    first, second = copies()
    context = grouped(first, second)
    once = choose([first, second], context=context)
    twice = choose([second, first], context=context)
    assert once is not None and twice is not None
    assert once.fact.claim_key == twice.fact.claim_key
    assert once.fact.verification_state == twice.fact.verification_state == "unreviewed"


def test_grouping_one_copy_does_not_collapse_an_ungrouped_outlet() -> None:
    first, second = copies()
    selection = choose([first, second], context=grouped(first))
    assert selection is not None
    assert selection.fact.verification_state == "corroborated"


def test_a_same_source_repeat_joins_a_grouped_copy() -> None:
    first, second = copies()
    repeat = stated(AGGREGATOR, "1250", record="2", evidence_class="secondary")
    selection = choose([first, second, repeat], context=grouped(first, second))
    assert selection is not None
    assert selection.fact.verification_state == "unreviewed"


def test_revoking_an_origin_group_restores_corroboration() -> None:
    first = stated(AGGREGATOR, "1250", evidence_class="secondary", at=T0)
    second = stated(AGGREGATOR_TWO, "1250", evidence_class="secondary", at=T0 + STEP)
    grouped_at = T0 + 2 * STEP
    revoked_at = T0 + 3 * STEP
    origins = Origins(
        snapshots=(
            OriginSnapshot(at=revoked_at, assigned={}),
            OriginSnapshot(at=grouped_at, assigned={first.key: GROUP, second.key: GROUP}),
        )
    )
    versions = history(
        Subject.of(first),
        [first, second],
        policy(),
        Context(ranks=RANKS, origins=origins),
    )
    assert [version.fact.verification_state for version in versions] == [
        "unreviewed",
        "corroborated",
        "unreviewed",
        "corroborated",
    ]
    assert versions[-1].fact.knowledge_to is None
