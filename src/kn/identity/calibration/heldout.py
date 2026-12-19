"""Fit weights on training folds and score auto-links on the held-out fold."""

from collections.abc import Sequence
from dataclasses import dataclass

from kn.identity.calibration.fit import fit_profile
from kn.identity.calibration.folds import grouped_folds
from kn.identity.calibration.measure import as_calibrated, auto_links, ordered, truth
from kn.identity.calibration.model import Pair, Sample
from kn.identity.calibration.pairs import components
from kn.identity.profiles import Profile


@dataclass
class _Tally:
    predicted: int = 0
    correct: int = 0
    recalled: int = 0
    positives: int = 0


def fitted_scores(
    rows: tuple[Sample, ...],
    positive: Sequence[Pair],
    negative: Sequence[Pair],
    profile: Profile,
) -> tuple[float, float] | None:
    if not positive:
        return None
    folds = grouped_folds(rows, components(rows))
    tally = _Tally()
    labeled = (*positive, *negative)
    for fold in range(max(folds.values(), default=-1) + 1):
        _score_fold(rows, labeled, positive, negative, profile, folds, fold, tally)
    if tally.positives == 0:
        return None
    precision = tally.correct / tally.predicted if tally.predicted else 0.0
    return precision, tally.recalled / tally.positives


def _score_fold(
    rows: tuple[Sample, ...],
    labeled: tuple[Pair, ...],
    positive: Sequence[Pair],
    negative: Sequence[Pair],
    profile: Profile,
    folds: dict[str, int],
    fold: int,
    tally: _Tally,
) -> None:
    train = tuple(pair for pair in labeled if _outside(pair, folds, fold))
    held = tuple(item for item in rows if folds[item.record_id] == fold)
    if not train or not held:
        return
    fitted = as_calibrated(fit_profile(profile, train))
    held_pos = tuple(pair for pair in positive if _inside(pair, folds, fold))
    held_neg = tuple(pair for pair in negative if _inside(pair, folds, fold))
    _add_links(tally, auto_links(held, fitted), held_pos, held_neg)


def _add_links(
    tally: _Tally,
    links: tuple[tuple[str, str], ...],
    held_pos: tuple[Pair, ...],
    held_neg: tuple[Pair, ...],
) -> None:
    found = set(links)
    labeled = truth(held_pos, held_neg)
    known = [pair for pair in found if pair in labeled]
    tally.predicted += len(known)
    tally.correct += sum(1 for pair in known if labeled[pair])
    tally.positives += len(held_pos)
    tally.recalled += sum(
        1 for pair in held_pos if ordered(pair.left.record_id, pair.right.record_id) in found
    )


def _outside(pair: Pair, folds: dict[str, int], fold: int) -> bool:
    return folds[pair.left.record_id] != fold and folds[pair.right.record_id] != fold


def _inside(pair: Pair, folds: dict[str, int], fold: int) -> bool:
    return folds[pair.left.record_id] == fold and folds[pair.right.record_id] == fold
