"""The reviewed retention policy, and the rules of the last one that bind later runs.

A sweep reads a reviewed policy file, and a run never sees that file. The sweep therefore records which
sources have ended and which purge scopes may return. The record stays until a sweep gets
another policy file, so a sweep that only removes expired captures changes no rule.
"""

from datetime import datetime
from pathlib import Path
from typing import Annotated

from pydantic import Field

from kn.archive.files import (
    exclusive_lock,
    publish,
    read_small,
    reclaim_staging,
    staging,
    synced_write,
)
from kn.archive.model import (
    MAX_MANIFEST,
    ArchiveError,
    Document,
    Moment,
    Segment,
    SourceID,
    VersionOne,
    decode,
    encode,
)

RULES_NAME = "retention-rules.json"
_STAGING = "_retention-rules"
POLICY_ENDED = "source_retention_ended"
_MAX_RETENTION_DAYS = 36_525


class SourceRetention(Document):
    retention_days: Annotated[int, Field(ge=0, le=_MAX_RETENTION_DAYS)] | None = None
    withdraw: bool = False
    reason: Segment = POLICY_ENDED

    @property
    def ended(self) -> bool:
        """Whether the rule withdraws every capture, also one of now."""
        return self.withdraw or self.retention_days == 0


class RetentionPolicy(Document):
    sources: dict[SourceID, SourceRetention] = Field(default_factory=dict)
    purge_scopes: tuple[Segment, ...] = ()
    # From when a capture may bring back what was purged under its deletion scope.
    readmit: dict[Segment, Moment] = Field(default_factory=dict)


class RetentionRules(Document):
    version: VersionOne = 1
    # Sources whose every capture is withdrawn, with the reason.
    ended: dict[SourceID, Segment] = Field(default_factory=dict)
    # From when purged content of a deletion scope may be captured again.
    readmitted: dict[Segment, Moment] = Field(default_factory=dict)

    @classmethod
    def of(cls, policy: RetentionPolicy) -> "RetentionRules":
        ended = {name: rule.reason for name, rule in policy.sources.items() if rule.ended}
        return cls(ended=ended, readmitted=policy.readmit)

    def readmits(self, scope: str, fetched_at: datetime) -> bool:
        since = self.readmitted.get(scope)
        return since is not None and fetched_at >= since


def record_rules(root: Path, policy: RetentionPolicy) -> None:
    rules = RetentionRules.of(policy)
    if read_rules(root) == rules:
        return
    with exclusive_lock(root / "locks" / _STAGING):
        reclaim_staging(root, _STAGING)
        with staging(root, _STAGING) as staged:
            pending = staged / RULES_NAME
            synced_write(pending, encode(rules))
            publish(pending, root / RULES_NAME, root)


def read_rules(root: Path) -> RetentionRules:
    path = root / RULES_NAME
    if path.is_symlink():
        raise ArchiveError("archive_symlink")
    if not path.exists():
        return RetentionRules()
    return decode(RetentionRules, read_small(path, MAX_MANIFEST), "retention_rules")
