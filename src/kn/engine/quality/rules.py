"""Declared quality rules: record checks, quarantine and batch-stop conditions.

`schema_drift` and `integrity_lost` concern the whole batch, so a runnable profile must list them.
`record_key_missing` and `time_invalid` stop the batch when listed and otherwise quarantine the
record. `quarantine_limit` and `volume_out_of_range` stop the batch when listed and otherwise make
the run `partial` with the condition recorded.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal, Never

from kn.engine.mapping.model import Problem
from kn.engine.mapping.values import native_number
from kn.identity.tracking.mapping import is_empty
from kn.sources.config.schema import CrawlerConfigError

type Condition = Literal[
    "record_key_missing",
    "time_invalid",
    "schema_drift",
    "integrity_lost",
    "quarantine_limit",
    "volume_out_of_range",
]
BATCH_CONDITIONS: frozenset[Condition] = frozenset({"schema_drift", "integrity_lost"})
RECORD_CONDITIONS = frozenset({"record_key_missing", "time_invalid"})


@dataclass(frozen=True, slots=True)
class QualityRules:
    required: tuple[str, ...]
    ranges: tuple[tuple[str, Decimal, Decimal], ...]
    min_records: int
    max_records: int
    quarantine_limit: int
    batch_stop: frozenset[str]

    @classmethod
    def from_config(
        cls, quality: Mapping[str, Any], number_fields: Iterable[str]
    ) -> "QualityRules":
        numbers = frozenset(number_fields)
        for index, item in enumerate(quality["ranges"]):
            if item["field"] not in numbers:
                _refuse(("quality", "ranges", index, "field"), "check ranges on mapped numbers")
        stops = frozenset(quality["batch_stop"])
        if not stops >= BATCH_CONDITIONS:
            _refuse(("quality", "batch_stop"), "stop batches on schema_drift and integrity_lost")
        volume = quality["expected_volume"]
        return cls(
            required=tuple(quality["required_fields"]),
            ranges=tuple(
                (item["field"], Decimal(str(item["min"])), Decimal(str(item["max"])))
                for item in quality["ranges"]
            ),
            min_records=volume["min"],
            max_records=volume["max"],
            quarantine_limit=quality["quarantine_limit"],
            batch_stop=stops,
        )

    def check(self, native: Mapping[str, Any]) -> list[Problem]:
        """Required fields must be stated with a value; numbers stay within declared ranges."""
        problems = [
            Problem("required_missing", name)
            for name in self.required
            if is_empty(native.get(name))
        ]
        for name, lower, upper in self.ranges:
            if is_empty(value := native.get(name)):
                continue
            try:
                inside = lower <= native_number(value) <= upper
            except ValueError:
                continue  # the field mapping reports the unreadable value
            if not inside:
                problems.append(Problem("out_of_range", name))
        return problems

    def stops(self, condition: Condition) -> bool:
        return condition in self.batch_stop or condition in BATCH_CONDITIONS


def _refuse(location: tuple[str | int, ...], hint: str) -> Never:
    raise CrawlerConfigError(location, "qualityRule", hint)
