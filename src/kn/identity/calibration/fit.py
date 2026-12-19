"""Fellegi-Sunter m and u estimates from labeled training pairs."""

import math
from collections import defaultdict
from collections.abc import Iterable

from kn.identity.calibration.model import CHANCE_MAX, CHANCE_MIN, LAPLACE, Pair
from kn.identity.matching.scoring import prepare, score
from kn.identity.profiles import Attribute, Profile

SCORE_ID = "kn:019b76da-a800-7000-8000-000000000001"


def fit_profile(profile: Profile, pairs: Iterable[Pair]) -> Profile:
    tallies: dict[str, dict[str, list[int]]] = {
        item.field_id: defaultdict(lambda: [0, 0]) for item in profile.attributes
    }
    totals = [0, 0]
    for pair in pairs:
        index = 0 if pair.match else 1
        totals[index] += 1
        left = prepare(profile, pair.left.attributes)
        right = prepare(profile, pair.right.attributes)
        candidate = score(profile, SCORE_ID, left, right)
        for feature in candidate.features:
            if feature.outcome in {"missing", "invalid"}:
                continue
            tallies[feature.field_id][feature.outcome][index] += 1
    attributes = tuple(
        _fit_attribute(item, tallies[item.field_id], totals) for item in profile.attributes
    )
    return Profile.model_validate({**profile.model_dump(), "attributes": attributes})


def _fit_attribute(
    attribute: Attribute, counts: dict[str, list[int]], totals: list[int]
) -> dict[str, object]:
    outcomes = tuple(level.outcome for level in attribute.agreements)
    width = len(outcomes)
    declared = {level.outcome: level for level in attribute.agreements}
    raw_m = [
        _chance(counts.get(outcome, [0, 0])[0], totals[0], width, declared[outcome].m)
        for outcome in outcomes
    ]
    raw_u = [
        _chance(counts.get(outcome, [0, 0])[1], totals[1], width, declared[outcome].u)
        for outcome in outcomes
    ]
    match = _distribution(raw_m)
    other = _distribution(raw_u)
    payload = attribute.model_dump()
    payload["agreements"] = tuple(
        {"outcome": outcome, "m": match[index], "u": other[index]}
        for index, outcome in enumerate(outcomes)
    )
    return payload


def _chance(count: int, total: int, width: int, fallback: float) -> float:
    if total <= 0:
        return fallback
    return (count + LAPLACE) / (total + LAPLACE * width)


def _distribution(raw: list[float]) -> list[float]:
    total = math.fsum(raw)
    scaled = [item / total for item in raw] if total else [1.0 / len(raw)] * len(raw)
    values = [min(CHANCE_MAX, max(CHANCE_MIN, item)) for item in scaled]
    drift = 1.0 - math.fsum(values)
    index = max(range(len(values)), key=values.__getitem__)
    values[index] = min(CHANCE_MAX, max(CHANCE_MIN, values[index] + drift))
    return values
