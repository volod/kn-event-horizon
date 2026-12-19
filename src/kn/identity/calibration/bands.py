"""Calibration error of match probabilities in equal-width bands."""

from collections.abc import Sequence

from kn.identity.calibration.measure import SCORE_ID, comparable
from kn.identity.calibration.model import BAND_COUNT, Band, Pair
from kn.identity.matching.scoring import prepare, score
from kn.identity.profiles import Profile


def probability_bands(pairs: Sequence[Pair], profile: Profile) -> tuple[tuple[Band, ...], float]:
    buckets: list[list[tuple[float, bool]]] = [[] for _ in range(BAND_COUNT)]
    for pair in pairs:
        left = prepare(profile, pair.left.attributes)
        right = prepare(profile, pair.right.attributes)
        if not pair.match and not comparable(profile, left, right):
            continue
        probability = score(profile, SCORE_ID, left, right).probability
        index = min(BAND_COUNT - 1, int(probability * BAND_COUNT))
        buckets[index].append((probability, pair.match))
    bands = []
    error = 0.0
    total = sum(len(bucket) for bucket in buckets)
    for index, bucket in enumerate(buckets):
        lower = index / BAND_COUNT
        upper = (index + 1) / BAND_COUNT
        bands.append(_band(lower, upper, bucket))
        error += bands[-1].error * bands[-1].count
    return tuple(bands), (error / total if total else 0.0)


def _band(lower: float, upper: float, bucket: list[tuple[float, bool]]) -> Band:
    if not bucket:
        return Band(
            lower=lower,
            upper=upper,
            count=0,
            mean_probability=0.0,
            match_rate=0.0,
            error=0.0,
        )
    mean = sum(item[0] for item in bucket) / len(bucket)
    rate = sum(1 for item in bucket if item[1]) / len(bucket)
    gap = abs(mean - rate)
    return Band(
        lower=lower,
        upper=upper,
        count=len(bucket),
        mean_probability=mean,
        match_rate=rate,
        error=gap,
    )
