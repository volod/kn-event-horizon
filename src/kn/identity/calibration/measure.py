"""Score labeled pairs with the match-resolution auto-link gates."""

from collections.abc import Sequence

from kn.identity.calibration.model import Pair, Sample, ThresholdScore
from kn.identity.matching.resolve import can_link
from kn.identity.matching.scoring import Value, blocks, prepare, score
from kn.identity.model import Candidate
from kn.identity.profiles import Profile

SCORE_ID = "kn:019b76da-a800-7000-8000-000000000001"


def as_calibrated(profile: Profile) -> Profile:
    return Profile.model_validate(
        {**profile.model_dump(), "calibrated": True, "calibration_ref": "eval:held-out"}
    )


def truth(positive: Sequence[Pair], negative: Sequence[Pair]) -> dict[tuple[str, str], bool]:
    labeled: dict[tuple[str, str], bool] = {}
    for pair in (*positive, *negative):
        labeled[ordered(pair.left.record_id, pair.right.record_id)] = pair.match
    return labeled


def auto_links(rows: tuple[Sample, ...], profile: Profile) -> tuple[tuple[str, str], ...]:
    prepared = {item.record_id: prepare(profile, item.attributes) for item in rows}
    forward, reverse = _ids(rows)
    found: list[tuple[str, str]] = []
    for item in rows:
        ranked = rank(profile, item.record_id, prepared, forward)
        if ranked and can_link(profile, ranked):
            found.append(ordered(item.record_id, reverse[ranked[0].kn_id]))
    return tuple(dict.fromkeys(found))


def rank(
    profile: Profile,
    record_id: str,
    prepared: dict[str, dict[str, Value]],
    forward: dict[str, str],
) -> tuple[Candidate, ...]:
    left = prepared[record_id]
    scored = [
        score(profile, forward[other_id], left, right)
        for other_id, right in prepared.items()
        if other_id != record_id and comparable(profile, left, right)
    ]
    return tuple(sorted(scored, key=lambda item: (-item.score, item.kn_id)))


def comparable(profile: Profile, left: dict[str, Value], right: dict[str, Value]) -> bool:
    remaining = [
        key
        for key in profile.blocking_keys
        if all(field in left and field in right for field in key)
    ]
    if remaining:
        return blocks(profile, left, right)
    return True


def _leaders(ranked: tuple[Candidate, ...], cutoff: float) -> tuple[Candidate, ...]:
    """Every candidate that shares the leading score, when that score reaches the cutoff.

    Their order is a record key order, so taking one of them would measure the keys.
    """
    if not ranked or ranked[0].probability < cutoff:
        return ()
    return tuple(item for item in ranked if item.score == ranked[0].score)


def threshold(
    rows: tuple[Sample, ...],
    profile: Profile,
    cutoff: float,
    labeled: dict[tuple[str, str], bool],
) -> ThresholdScore:
    prepared = {item.record_id: prepare(profile, item.attributes) for item in rows}
    forward, reverse = _ids(rows)
    predicted: set[tuple[str, str]] = set()
    for item in rows:
        ranked = rank(profile, item.record_id, prepared, forward)
        for leader in _leaders(ranked, cutoff):
            predicted.add(ordered(item.record_id, reverse[leader.kn_id]))
    positives = sum(1 for match in labeled.values() if match)
    known = [pair for pair in predicted if pair in labeled]
    true_positive = sum(1 for pair in known if labeled[pair])
    precision = true_positive / len(known) if known else 0.0
    recall = true_positive / positives if positives else 0.0
    return ThresholdScore(
        precision=precision, recall=recall, predicted=len(known), positives=positives
    )


def link_scores(
    links: tuple[tuple[str, str], ...], labeled: dict[tuple[str, str], bool], positives: int
) -> tuple[float, float]:
    known = [pair for pair in links if pair in labeled]
    true_positive = sum(1 for pair in known if labeled[pair])
    precision = true_positive / len(known) if known else 0.0
    recall = true_positive / positives if positives else 0.0
    return precision, recall


def ordered(left: str, right: str) -> tuple[str, str]:
    return (left, right) if left <= right else (right, left)


def _ids(rows: tuple[Sample, ...]) -> tuple[dict[str, str], dict[str, str]]:
    forward = {
        item.record_id: f"kn:019b76da-a800-7000-8000-{index:012x}"
        for index, item in enumerate(rows, 1)
    }
    return forward, {kn_id: record_id for record_id, kn_id in forward.items()}
