"""Independent origins for corroboration.

A claim's default origin is its curated citation when present, otherwise its cited source.
A reviewed origin-group decision assigns claims that copy one report to one shared origin.
Ranking still uses source IDs; only verification and candidate support count origins.
"""

from collections.abc import Collection, Iterable
from datetime import datetime
from typing import Self

from pydantic import Field, model_validator

from kn.evidence.model import Claim
from kn.review.model import Frozen, Instant, Text

SOURCE_PREFIX = "source:"
GROUP_PREFIX = "group:"


class OriginSnapshot(Frozen):
    """Origin-group assignments visible from one recording time."""

    at: Instant
    assigned: dict[Text, Text]


class Origins(Frozen):
    """Reviewed origin-group assignments by claim key, each with its recording time."""

    snapshots: tuple[OriginSnapshot, ...] = ()
    assigned: dict[Text, Text] = Field(default_factory=dict)
    recorded: dict[Text, Instant] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def _raw_groups(cls, data: object) -> object:
        if isinstance(data, dict):
            _check_assigned(data.get("assigned") or {})
            for snapshot in data.get("snapshots") or ():
                assigned = (
                    snapshot.get("assigned")
                    if isinstance(snapshot, dict)
                    else getattr(snapshot, "assigned", {})
                )
                _check_assigned(assigned or {})
        return data

    @model_validator(mode="after")
    def _groups(self) -> Self:
        _check_assigned(self.assigned)
        for snapshot in self.snapshots:
            _check_assigned(snapshot.assigned)
        missing = set(self.assigned) - set(self.recorded)
        extra = set(self.recorded) - set(self.assigned)
        if missing or extra:
            raise ValueError("each origin-group assignment names its recording time")
        return self

    def at(self, instant: datetime) -> Self:
        """Only assignments recorded by the instant; a later grouping never rewrites history."""
        if self.snapshots:
            visible = [state for state in self._ordered() if state.at <= instant]
            if not visible:
                return type(self)()
            state = visible[-1]
            return type(self)(
                assigned=state.assigned,
                recorded={key: state.at for key in state.assigned},
            )
        assigned = {
            key: group for key, group in self.assigned.items() if self.recorded[key] <= instant
        }
        return type(self)(
            assigned=assigned,
            recorded={key: self.recorded[key] for key in assigned},
        )

    def _ordered(self) -> tuple[OriginSnapshot, ...]:
        return tuple(sorted(self.snapshots, key=lambda state: state.at))


def default_origin(claim: Claim) -> str:
    """Cited source, or the curated citation when the evidence names one."""
    cited = claim.evidence.cited_source_id
    return SOURCE_PREFIX + (cited or claim.source_id)


def independent_origins(claims: Iterable[Claim], origins: Origins) -> frozenset[str]:
    """Distinct origins of these claims after applying reviewed origin-group decisions."""
    parent: dict[str, str] = {}

    def find(node: str) -> str:
        parent.setdefault(node, node)
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    def union(left: str, right: str) -> None:
        first, second = find(left), find(right)
        if first != second:
            parent[second] = first

    keys: list[str] = []
    for claim in claims:
        keys.append(claim.key)
        union(claim.key, default_origin(claim))
        group = origins.assigned.get(claim.key)
        if group is not None:
            union(claim.key, GROUP_PREFIX + group)
    return frozenset(find(key) for key in keys)


def origin_times(origins: Origins, claims: Collection[Claim]) -> set[datetime]:
    """When origin-group decisions about these claims change; other assignments add no replay."""
    keys = {claim.key for claim in claims}
    if not origins.snapshots:
        return {time for key, time in origins.recorded.items() if key in keys}
    changed: set[datetime] = set()
    last: dict[str, str] = {}
    for state in origins._ordered():
        seen = {key: state.assigned[key] for key in keys if key in state.assigned}
        if seen != last:
            changed.add(state.at)
            last = seen
    return changed


def _check_assigned(assigned: object) -> None:
    if not isinstance(assigned, dict):
        return
    for key, group in assigned.items():
        if not isinstance(key, str) or not isinstance(group, str):
            raise ValueError("use a nonempty origin group ID")
        if not key.strip() or not group.strip():
            raise ValueError("use a nonempty origin group ID")
