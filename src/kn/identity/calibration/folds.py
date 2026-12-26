"""Deterministic held-out folds grouped by proven identity."""

import hashlib
from collections import Counter
from collections.abc import Iterable

from kn.identity.calibration.model import FOLD_COUNT, Sample
from kn.identity.calibration.pairs import group_statements, latest


def fold_of(statement: str, folds: int = FOLD_COUNT) -> int:
    digest = hashlib.sha256(statement.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") % folds


def grouped_folds(samples: Iterable[Sample], labels: dict[str, str]) -> dict[str, int]:
    """The fold of each record, from what its proven group states, so a group is never split.

    Groups that state the same, such as variants that differ only in the KN ID of their part, take
    the following folds in the order in which they are listed.
    """
    statements = group_statements(latest(samples), labels)
    folds: dict[str, int] = {}
    listed: Counter[str] = Counter()
    for record_id, statement in statements.items():
        label = labels.get(record_id, record_id)
        if label not in folds:
            folds[label] = (fold_of(statement) + listed[statement]) % FOLD_COUNT
            listed[statement] += 1
    return {record_id: folds[labels.get(record_id, record_id)] for record_id in statements}
