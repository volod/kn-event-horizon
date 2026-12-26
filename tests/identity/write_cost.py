"""Compare the largest warm read with the smallest baseline, including its sources."""

from collections import Counter
from dataclasses import dataclass, field, fields
from operator import attrgetter

MAX_BLOCK_RATIO = 2
REPORTED_SOURCES = 8
GUIDE = "docs/guide/development.md#a-work-count-test-fails"


@dataclass(frozen=True)
class Cost:
    statements: int
    scans: int
    rows: int
    blocks: int
    steps: int
    elements: int
    file_bytes: int
    sources: dict[str, Counter[str]] = field(compare=False, repr=False)
    phase: str = field(default="after ANALYZE", compare=False)


def measure(sources: dict[str, Counter[str]], phase: str) -> Cost:
    return Cost(
        **{name: found.total() for name, found in sources.items()}, sources=sources, phase=phase
    )


def extra(cost: Cost, baseline: Cost) -> Cost:
    """Isolate a plant even when a cheaper foreign key plan offsets the extra rows."""
    return measure(
        {name: found - baseline.sources[name] for name, found in cost.sources.items()},
        "plant above baseline",
    )


def _violations(small: list[Cost], large: list[Cost]) -> dict[str, tuple[int, int]]:
    pairs = {}
    for item in fields(Cost):
        if not item.compare:
            continue
        value = attrgetter(item.name)
        low = min(range(len(small)), key=lambda i: value(small[i]))
        high = max(range(len(large)), key=lambda i: value(large[i]))
        limit = MAX_BLOCK_RATIO if item.name == "blocks" else 1
        if value(large[high]) > limit * value(small[low]):
            pairs[item.name] = low, high
    return pairs


def growth(small: list[Cost], large: list[Cost]) -> set[str]:
    return set(_violations(small, large))


def report(small: list[Cost], large: list[Cost]) -> str:
    pairs = _violations(small, large)
    result = "Possible growth" if pairs else "No growth detected"
    lines = [f"{result}. Follow {GUIDE}."]
    for name, (low, high) in pairs.items():
        first, other = small[low], large[high]
        lines.append(
            f"{name}: {getattr(first, name)} -> {getattr(other, name)} "
            f"(small size, submit {low + 1}, {first.phase} to large size, submit {high + 1}, {other.phase})"
        )
        old, new = first.sources[name], other.sources[name]
        changed = sorted(old | new, key=lambda source: -abs(new[source] - old[source]))
        lines += [
            f"  {source}: {old[source]} -> {new[source]}"
            for source in changed[:REPORTED_SOURCES]
            if old[source] != new[source]
        ]
    for label, costs in (("small", small), ("large", large)):
        lines += [f"{label} size, submit {number}: {cost}" for number, cost in enumerate(costs, 1)]
    # The same query can return more rows without changing its execution count.
    lines.append("SQL inventory across samples")
    lines.extend(sorted({sql for cost in (*small, *large) for sql in cost.sources["statements"]}))
    return "\n".join(lines)
