"""Selection gives the same winners, groups and conflicts when every key is replaced.

The expected outcomes are literal: they are the key-independent baseline of record 0138.
"""

import random
from collections.abc import Mapping
from datetime import timedelta
from typing import Any

import pytest

from kn.evidence.model import Claim
from kn.evidence.policy import UpdatePolicy
from kn.evidence.ranking import Context, Reviews
from kn.evidence.records import Time
from kn.evidence.selection import Selection, Subject, select
from tests.evidence.selection_fixtures import (
    AGGREGATOR,
    AGGREGATOR_TWO,
    MAKER,
    MAKER_THREE,
    MAKER_TWO,
    RANKS,
    T0,
    emptied,
    name,
    operator,
    policy,
    stated,
)
from tests.key_schemes import ORIGINAL, SCHEMES, archive_id, keys_from

TOLERANT = {"valueTolerance": 1}
RANDOM_SETS = 60
EMPTIED_SHARE = 0.25
LATER = T0 + timedelta(days=1)
type Named = Mapping[str, Claim]

pytestmark = pytest.mark.parametrize("scheme", SCHEMES)


def say(scheme: str, source: str, value: Any, record: str = "1", **changes: Any) -> Claim:
    """A claim whose capture has an unrelated archive ID under each scheme."""
    item = stated(source, value, record=record, **changes)
    fetch = archive_id(scheme, f"{source}/{record}")
    evidence = item.evidence.model_copy(update={"fetch_id": fetch, "archive_record_id": fetch})
    return item.model_copy(update={"evidence": evidence})


def summary(
    claims: Named, rule: UpdatePolicy, context: Context | None = None, **options: Any
) -> dict[str, Any]:
    """The selection with every key replaced by its claim's label."""
    known = context or Context(ranks=RANKS)
    at = max(item.recorded_at for item in claims.values())
    subject = Subject.of(next(iter(claims.values())))
    selection = select(subject, claims.values(), rule, known, at, **options)
    return {} if selection is None else _labelled(claims, selection)


def _labelled(claims: Named, selection: Selection) -> dict[str, Any]:
    names = {item.key: label for label, item in claims.items()}
    fact = selection.fact
    runner_up = fact.runner_up_criteria
    return {
        "selected": names.get(fact.claim_key or ""),
        "unresolved": fact.unresolved_reason,
        "why": (fact.outcome, fact.deciding_criterion, fact.verification_state),
        "winner": fact.winner_criteria,
        "runner_up": runner_up,
        "valid_from": fact.valid_from,
        "members": [names[key] for key in selection.members],
        "claims": {
            names[row.claim_key]: (row.outcome, row.criterion) for row in selection.explained
        },
        "items": {
            (item.kind, item.reason_code): sorted(names[key] for key in item.candidates)
            for item in selection.items
        },
    }


def test_an_accumulated_tolerance_chain_groups_from_the_lowest_value(scheme: str) -> None:
    with keys_from(scheme):
        claims = {
            number: say(scheme, source, number)
            for number, source in (("0", MAKER_TWO), ("1", MAKER), ("2", MAKER_THREE))
        }
        found = summary(claims, policy(mode="accumulate", **TOLERANT))
    assert found["members"] == ["0", "2"] and found["selected"] == "0"
    assert found["claims"] == {
        "0": ("filled", "first_eligible"),
        "1": ("corroborated", "first_eligible"),
        "2": ("filled", "first_eligible"),
    }


def test_an_equal_rank_tolerance_chain_conflicts(scheme: str) -> None:
    with keys_from(scheme):
        claims = {
            number: say(scheme, source, number)
            for number, source in (("0", MAKER_TWO), ("1", MAKER), ("2", MAKER_THREE))
        }
        found = summary(claims, policy(**TOLERANT))
    assert found["unresolved"] == "conflict" and found["selected"] is None
    assert found["items"] == {("fact_conflict", "equal_rank_disagreement"): ["0", "1", "2"]}
    assert (found["winner"].source_id, found["runner_up"].source_id) == (MAKER_TWO, MAKER_THREE)


def test_a_stronger_middle_value_takes_the_lower_neighbour(scheme: str) -> None:
    with keys_from(scheme):
        claims = {
            "0": say(scheme, AGGREGATOR_TWO, "0"),
            "1": say(scheme, MAKER, "1"),
            "2": say(scheme, AGGREGATOR, "2"),
        }
        found = summary(claims, policy(**TOLERANT))
    assert found["selected"] == "1" and found["runner_up"].source_id == AGGREGATOR
    assert found["claims"] == {
        "0": ("corroborated", "source_rank"),
        "1": ("filled", "source_rank"),
        "2": ("ignored", "source_rank"),
    }


def test_equal_support_is_cited_by_value_source_observation_and_journal(scheme: str) -> None:
    with keys_from(scheme):
        close = {"high": say(scheme, MAKER, "11"), "low": say(scheme, MAKER_TWO, "10")}
        assert summary(close, policy(**TOLERANT))["selected"] == "low"
        sources = {"two": say(scheme, MAKER_TWO, "10"), "one": say(scheme, MAKER, "10")}
        assert summary(sources, policy())["selected"] == "one"
        older = T0 - timedelta(days=3)
        observed = {
            "old": say(scheme, MAKER, "10", "1", fetched_at=older),
            "new": say(scheme, MAKER, "10", "2"),
        }
        assert summary(observed, policy())["selected"] == "new"
        records = {key: say(scheme, MAKER, "10", key) for key in ("b", "a", "c")}
        context = Context(ranks=RANKS, positions=journaled(records))
        assert summary(records, policy(), context)["selected"] == "b"


def test_a_locator_that_holds_a_producer_key_never_decides(scheme: str) -> None:
    """The package import cites the producer's claim key in the locator."""
    with keys_from(scheme):
        claims = {}
        for label in ("first", "second", "third"):
            item = say(scheme, MAKER, "10", label)
            locator = f"claim:{archive_id(scheme, label)}/1/CC0-1.0"
            evidence = item.evidence.model_copy(update={"locator": locator})
            claims[label] = item.model_copy(update={"evidence": evidence})
        context = Context(ranks=RANKS, positions=journaled(claims))
        assert summary(claims, policy(), context)["selected"] == "first"


def test_equal_members_of_one_version_are_cited_by_locator(scheme: str) -> None:
    ids = [f"kn:0190a5f0-0000-7000-8000-{number:012x}" for number in (7, 8)]
    random.Random(scheme).shuffle(ids)
    with keys_from(scheme):
        claims = {}
        for label, kn_id in zip(("/a", "/b"), ids, strict=True):
            item = say(scheme, MAKER, operator(kn_id), original_value="")
            evidence = item.evidence.model_copy(update={"locator": label})
            claims[label] = item.model_copy(update={"evidence": evidence})
        context = Context(ranks=RANKS, positions=journaled(claims))
        assert summary(claims, policy(mode="accumulate"), context)["selected"] == "/a"


def test_an_evidence_class_that_no_criterion_ranks_still_orders(scheme: str) -> None:
    rule = policy(priorityCriteria=["source_rank", "data_time"])
    with keys_from(scheme):
        claims = {
            level: say(scheme, MAKER, "10", level, evidence_class=level)
            for level in ("secondary", "primary")
        }
        assert summary(claims, rule)["selected"] == "primary"


def test_equal_claims_outside_the_journal_are_cited_by_what_they_state(scheme: str) -> None:
    with keys_from(scheme):
        early, late = (Time(at=T0 - timedelta(days=day), precision="day") for day in (9, 2))
        claims = {
            "late": say(scheme, MAKER, "10", "1", published=late),
            "early": say(scheme, MAKER, "10", "2", published=early),
        }
        assert summary(claims, policy())["selected"] == "early"


def test_different_objects_conflict_whatever_their_ids(scheme: str) -> None:
    ids = [f"kn:0190a5f0-0000-7000-8000-{number:012x}" for number in (7, 8)]
    random.Random(scheme).shuffle(ids)
    with keys_from(scheme):
        claims = {
            "first": say(scheme, MAKER, operator(ids[0])),
            "second": say(scheme, MAKER_TWO, operator(ids[1])),
        }
        for mode in ("priority", "latest_observed", "fixed"):
            found = summary(claims, policy(mode=mode))
            assert found["unresolved"] == "conflict"
            assert found["winner"].source_id == MAKER
            assert found["runner_up"].source_id == MAKER_TWO


def test_tied_fixed_values_show_the_declared_first_holder(scheme: str) -> None:
    with keys_from(scheme):
        claims = {
            "beta": say(scheme, MAKER, name("Beta")),
            "alpha": say(scheme, MAKER_TWO, name("Alpha")),
            "gamma": say(scheme, AGGREGATOR, name("Gamma")),
        }
        found = summary(claims, policy(mode="fixed"))
        assert found["items"] == {
            ("fixed_value_change", "fixed_values_tie"): ["alpha", "beta", "gamma"]
        }
        assert found["winner"].source_id == MAKER_TWO and found["runner_up"].source_id == MAKER
        # Two values accepted at one instant tie as well.
        context = Context(
            ranks=RANKS,
            reviews=Reviews(selected={claims[key].key: LATER for key in ("beta", "alpha")}),
        )
        found = summary(claims, policy(mode="fixed"), context)
        assert found["unresolved"] == "conflict" and found["winner"].source_id == MAKER_TWO


def test_the_strongest_empty_claim_explains_a_cleared_or_held_field(scheme: str) -> None:
    with keys_from(scheme):
        first, second = say(scheme, AGGREGATOR, "10"), say(scheme, MAKER, "20")
        claims = {
            "weak": first,
            "strong": second,
            "weak-empty": emptied(first, LATER),
            "strong-empty": emptied(second, LATER),
        }
        cleared = summary(claims, policy(emptyValueHandling="allow_clear"))
        held = summary(claims, policy())
    assert cleared["unresolved"] == "cleared" and cleared["winner"].source_id == MAKER
    assert held["items"][("empty_claim", "outranking_empty_claim")] == [
        "strong-empty",
        "weak-empty",
    ]


def test_branched_corrections_at_one_time_give_one_successor_set(scheme: str) -> None:
    with keys_from(scheme):
        base = say(scheme, MAKER, "1", valid=T0)

        def follow(previous: Claim, value: str, record: str, days: int, kind: str) -> Claim:
            return say(
                scheme,
                MAKER,
                value,
                record,
                at=LATER,
                valid=T0 + timedelta(days=days),
                change_kind="changed",
                supersedes=previous.key,
                revision_kind=kind,
            )

        scheduled = follow(base, "2", "2", 10, "scheduled")
        claims = {
            "base": base,
            "scheduled": scheduled,
            "early": follow(scheduled, "3", "3", 20, "correction"),
            "late": follow(scheduled, "4", "4", 40, "correction"),
        }

        def at(days: int) -> str | None:
            return summary(claims, policy(), valid_time=T0 + timedelta(days=days)).get("selected")

        assert [at(day) for day in (15, 30, 50)] == ["base", "early", "late"]


def test_one_source_with_two_newest_values_conflicts(scheme: str) -> None:
    with keys_from(scheme):
        claims = {
            "old": say(scheme, MAKER, "1", "1", valid=T0 - timedelta(days=9)),
            "low": say(scheme, MAKER, "5", "2", valid=T0),
            "high": say(scheme, MAKER, "9", "3", valid=T0),
        }
        tied = summary(claims, policy())
        latest = summary(claims, policy(mode="latest_observed"))
        del claims["high"]
        newest = summary(claims, policy())
    assert tied["unresolved"] == latest["unresolved"] == "conflict"
    assert latest["items"] == {("fact_conflict", "equal_rank_disagreement"): ["high", "low"]}
    assert newest["selected"] == "low" and newest["why"][1] == "data_time"


def test_random_claim_sets_do_not_depend_on_keys(scheme: str) -> None:
    for seed in range(RANDOM_SETS):
        with keys_from(ORIGINAL):
            expected = _random_outcome(ORIGINAL, seed)
        with keys_from(scheme):
            assert _random_outcome(scheme, seed) == expected, seed


def _random_outcome(scheme: str, seed: int) -> dict[str, Any]:
    """Few sources, values and times, so that most claims of a set tie on something."""
    draw = random.Random(seed)
    claims: dict[str, Claim] = {}
    for number in range(draw.randint(2, 6)):
        item = say(
            scheme,
            draw.choice((MAKER, MAKER_TWO, AGGREGATOR)),
            draw.choice(("0", "1", "2", "3")),
            str(number),
            valid=draw.choice((None, T0, T0 - timedelta(days=5))),
        )
        claims[str(number)] = item
        if draw.random() < EMPTIED_SHARE:
            claims[f"{number}-empty"] = emptied(item, LATER)
    positions = journaled(claims)
    order = list(claims.items())
    random.Random(scheme).shuffle(order)
    claims = dict(order)
    rule = policy(
        mode=draw.choice(("priority", "latest_observed", "accumulate", "fixed")),
        emptyValueHandling=draw.choice(("review", "allow_clear")),
        valueTolerance=draw.choice((0, 1)),
    )
    accepted = draw.sample(sorted(claims), draw.choice((0, 0, 1, 2)))
    reviews = Reviews(selected={claims[label].key: LATER for label in accepted})
    return summary(claims, rule, Context(ranks=RANKS, positions=positions, reviews=reviews))


def journaled(claims: Named) -> dict[str, int]:
    """Journal positions by version ID in listing order, as the identity state gives them."""
    return {item.source_version_id: number for number, item in enumerate(claims.values())}
