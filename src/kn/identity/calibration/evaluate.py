"""Precision, recall, calibration error, and the auto-link gate."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from kn.identity.calibration.bands import probability_bands
from kn.identity.calibration.heldout import fitted_scores
from kn.identity.calibration.measure import as_calibrated, auto_links, link_scores, threshold, truth
from kn.identity.calibration.model import (
    MIN_HELD_OUT_POSITIVES,
    MIN_LINK_PRECISION,
    Band,
    ClassReport,
    Pair,
    Sample,
    ThresholdScore,
)
from kn.identity.calibration.pairs import latest, masked_sample, pair_sets
from kn.identity.profiles import Profile


@dataclass(frozen=True)
class Measured:
    review: ThresholdScore
    link: ThresholdScore
    auto_precision: float
    auto_recall: float
    bands: tuple[Band, ...]
    ece: float


def evaluate_class(samples: Iterable[Sample], profile: Profile) -> ClassReport:
    rows = latest(item for item in samples if item.entity_class == profile.entity_class)
    pairs = pair_sets(rows, profile)
    masked = tuple(masked_sample(profile, item) for item in rows)
    measured = measure(masked, pairs.positive, pairs.negative, profile)
    fitted = fitted_scores(masked, pairs.positive, pairs.negative, profile)
    held_out = len(pairs.positive)
    gate, reason = _gate(held_out, measured.auto_precision)
    if gate != "calibrated" and fitted is not None:
        fitted_gate, _fitted_reason = _gate(held_out, fitted[0])
        if fitted_gate == "calibrated":
            reason = "fitted_weights_meet_gate"
    return ClassReport(
        entity_class=profile.entity_class,
        records=len(rows),
        positive_pairs=held_out,
        negative_pairs=len(pairs.negative),
        held_out_positive_pairs=held_out,
        review=measured.review,
        link=measured.link,
        auto_link_precision=measured.auto_precision,
        auto_link_recall=measured.auto_recall,
        expected_calibration_error=measured.ece,
        bands=measured.bands,
        gate=gate,
        reason=reason,
        fitted_auto_link_precision=None if fitted is None else fitted[0],
        fitted_auto_link_recall=None if fitted is None else fitted[1],
    )


def measure(
    rows: tuple[Sample, ...],
    positive: Sequence[Pair],
    negative: Sequence[Pair],
    profile: Profile,
) -> Measured:
    calibrated = as_calibrated(profile)
    labeled = truth(positive, negative)
    links = auto_links(rows, calibrated)
    review = threshold(rows, profile, profile.review_threshold, labeled)
    link = threshold(rows, profile, profile.link_threshold, labeled)
    auto_precision, auto_recall = link_scores(links, labeled, len(positive))
    bands, ece = probability_bands((*positive, *negative), profile)
    return Measured(review, link, auto_precision, auto_recall, bands, ece)


def _gate(held_out: int, precision: float) -> tuple[str, str]:
    if held_out < MIN_HELD_OUT_POSITIVES:
        return "review_only", "held_out_positive_pairs_below_200"
    if precision < MIN_LINK_PRECISION:
        return "review_only", "precision_below_gate"
    return "calibrated", "gate_passed"
