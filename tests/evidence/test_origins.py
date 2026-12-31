"""Corroboration counts independent origins, not distinct source IDs."""

from datetime import datetime, timedelta
from itertools import permutations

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
