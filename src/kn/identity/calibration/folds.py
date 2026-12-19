"""Deterministic held-out folds grouped by proven identity."""

import hashlib
from collections.abc import Iterable

from kn.identity.calibration.model import FOLD_COUNT, Sample
from kn.identity.calibration.pairs import latest


def fold_of(record_id: str, folds: int = FOLD_COUNT) -> int:
    digest = hashlib.sha256(record_id.encode("ascii")).digest()
    return int.from_bytes(digest[:8], "big") % folds


def grouped_folds(samples: Iterable[Sample], labels: dict[str, str]) -> dict[str, int]:
    assigned: dict[str, int] = {}
    for item in latest(samples):
        group = labels.get(item.record_id, item.record_id)
        assigned[item.record_id] = fold_of(group)
    return assigned
