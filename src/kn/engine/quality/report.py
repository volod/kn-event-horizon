"""Batch quality results: quarantined records, met conditions and the stop decision.

The report is value-free. It names native fields, rules and JSON Pointers into retained archive
records, so a reviewer opens the evidence from the archive instead of from the report.
"""

import json
import logging
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

from kn.engine.mapping.model import Problem
from kn.engine.outcomes import ErrorCode, RunFailure
from kn.engine.quality.rules import RECORD_CONDITIONS, Condition, QualityRules

QUALITY_DIRECTORY = "ingestion"
_LOG = logging.getLogger("kn.engine.quality")


class BatchStop(RunFailure):
    """A declared condition stopped the batch; nothing it contains is loaded."""

    def __init__(self, condition: Condition, report: "QualityReport | None" = None) -> None:
        code: ErrorCode = "schema_drift" if condition == "schema_drift" else "integrity_lost"
        super().__init__(code)
        self.condition = condition
        self.report = report


@dataclass(frozen=True, slots=True)
class Quarantined:
    locator: str
    archive_record_id: str
    problems: tuple[Problem, ...]


@dataclass(slots=True)
class QualityReport:
    records: int = 0
    quarantined: list[Quarantined] = field(default_factory=list)
    # Conditions met without stopping the batch; each makes the run partial.
    conditions: list[str] = field(default_factory=list)
    stop: str | None = None
    conversions: Counter[str] = field(default_factory=Counter)
    concept_mappings: Counter[str] = field(default_factory=Counter)

    def quarantine(self, locator: str, record_id: str, problems: tuple[Problem, ...]) -> None:
        unique = tuple(dict.fromkeys(problems))
        self.quarantined.append(Quarantined(locator, record_id, unique))

    def note(self, condition: str) -> None:
        if condition not in self.conditions:
            self.conditions.append(condition)

    @property
    def incomplete(self) -> bool:
        return bool(self.quarantined or self.conditions)

    def assess(self, rules: QualityRules, *, complete: bool = True) -> None:
        """Apply the declared batch conditions; raises `BatchStop` for a listed one.

        The volume of an incomplete listing says nothing about the source, so it is not checked.
        """
        for item in self.quarantined:
            for problem in item.problems:
                if problem.rule in RECORD_CONDITIONS:
                    self._condition(rules, cast(Condition, problem.rule))
        if complete and not rules.min_records <= self.records <= rules.max_records:
            self._condition(rules, "volume_out_of_range")
        if len(self.quarantined) > rules.quarantine_limit:
            self._condition(rules, "quarantine_limit")

    def _condition(self, rules: QualityRules, condition: Condition) -> None:
        if rules.stops(condition):
            raise BatchStop(condition)
        if condition not in RECORD_CONDITIONS:
            self.note(condition)

    def summary(self) -> dict[str, object]:
        rules = Counter(problem.rule for item in self.quarantined for problem in item.problems)
        return {
            "records": self.records,
            "quarantined": len(self.quarantined),
            "rules": dict(sorted(rules.items())),
            "conditions": list(self.conditions),
            "batch_stop": self.stop,
            "conversions": dict(sorted(self.conversions.items())),
            "concept_mappings": dict(sorted(self.concept_mappings.items())),
        }

    def write(self, data_dir: Path, run_id: str, attempt: int) -> Path:
        """Store the full report under `$DATA_DIR/ingestion/<run-id>/` and log its summary."""
        records = [
            {
                "locator": item.locator,
                "archive_record_id": item.archive_record_id,
                "problems": [{"rule": p.rule, "native": p.native} for p in item.problems],
            }
            for item in self.quarantined
        ]
        directory = data_dir / QUALITY_DIRECTORY / run_id
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"quality-{attempt}.json"
        document = {**self.summary(), "quarantined_records": records}
        path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="ascii")
        _LOG.info(json.dumps({"event": "quality", "run_id": run_id, **self.summary()}))
        return path
