"""The pairs of entity classes that one object cannot have together."""

import json
from functools import cache
from pathlib import Path

from kn.semantic.structure import Snapshot, refuse

CORE = "core"
CORE_SEEDS = Path(__file__).with_name("resources") / f"{CORE}.json"


@cache
def disjoint_pairs() -> frozenset[frozenset[str]]:
    """The reviewed pairs, from the same packaged file that a rebuild loads."""
    rows = json.loads(CORE_SEEDS.read_bytes())["snapshot"]["disjoint_classes"]
    return frozenset(frozenset({row["class_id"], row["other_id"]}) for row in rows)


def validate_disjoint(data: Snapshot) -> None:
    """One order for each pair, so a pair cannot be stated twice or name one class twice."""
    for index, row in enumerate(data.get("disjoint_classes", [])):
        if row["class_id"] >= row["other_id"]:
            refuse(("disjoint_classes", index), "disjoint", "name two classes in sorted order")
