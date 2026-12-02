"""Declared quality rules quarantine records, stop batches and report without values."""

import json
from pathlib import Path
from typing import Any

import pytest

from kn.engine.mapping.model import Problem
from kn.engine.quality.report import BatchStop, QualityReport
from kn.engine.quality.rules import QualityRules
from kn.sources.config.schema import CrawlerConfigError

STOPS = ["schema_drift", "integrity_lost"]


def quality(**changes: Any) -> QualityRules:
    declared = {
        "required_fields": ["id", "name"],
        "ranges": [{"field": "mass", "min": 0, "max": 2.5}],
        "expected_volume": {"min": 1, "max": 3},
        "quarantine_limit": 1,
        "batch_stop": STOPS,
        **changes,
    }
    return QualityRules.from_config(declared, ["mass"])


def report(*problems: tuple[Problem, ...], records: int = 2) -> QualityReport:
    result = QualityReport(records=records)
    for number, found in enumerate(problems):
        result.quarantine(f"/records/{number}", "urn:uuid:record", found)
    return result


def test_record_checks_cover_required_fields_and_ranges() -> None:
    rules = quality()
    assert rules.check({"id": "1", "name": "A", "mass": "2.5"}) == []
    assert rules.check({"id": "1", "name": " ", "mass": 2.51}) == [
        Problem("required_missing", "name"),
        Problem("out_of_range", "mass"),
    ]
    assert rules.check({"id": "1", "name": "A", "mass": "heavy"}) == []
    assert rules.check({"id": "1", "name": "A", "mass": None}) == []


def test_unlisted_conditions_quarantine_or_mark_the_run_partial() -> None:
    result = report((Problem("record_key_missing", "id"),), (Problem("out_of_range", "mass"),))
    result.records = 5
    result.assess(quality())
    assert result.conditions == ["volume_out_of_range", "quarantine_limit"]
    assert result.incomplete and result.stop is None
    assert result.summary()["rules"] == {"out_of_range": 1, "record_key_missing": 1}


@pytest.mark.parametrize(
    ("condition", "found", "records"),
    [
        ("record_key_missing", (Problem("record_key_missing", "id"),), 2),
        ("time_invalid", (Problem("time_invalid", "updated"),), 2),
        ("quarantine_limit", (Problem("required_missing", "name"),), 2),
        ("volume_out_of_range", (), 9),
    ],
)
def test_listed_conditions_stop_the_batch(
    condition: str, found: tuple[Problem, ...], records: int
) -> None:
    result = report(found, found, records=records) if found else report(records=records)
    with pytest.raises(BatchStop) as stopped:
        result.assess(quality(batch_stop=[*STOPS, condition], quarantine_limit=1))
    assert stopped.value.condition == condition
    assert (stopped.value.code, stopped.value.status) == ("integrity_lost", "failed")


def test_an_incomplete_listing_is_not_held_to_the_expected_volume() -> None:
    result = report(records=9)
    result.assess(quality(batch_stop=[*STOPS, "volume_out_of_range"]), complete=False)
    assert result.conditions == []


def test_runnable_profiles_stop_on_batch_integrity_and_check_mapped_numbers() -> None:
    with pytest.raises(CrawlerConfigError, match="batch_stop"):
        quality(batch_stop=["schema_drift"])
    with pytest.raises(CrawlerConfigError, match="ranges"):
        QualityRules.from_config(
            {
                "required_fields": [],
                "ranges": [{"field": "name", "min": 0, "max": 1}],
                "expected_volume": {"min": 0, "max": 1},
                "quarantine_limit": 0,
                "batch_stop": STOPS,
            },
            ["mass"],
        )


def test_the_report_names_rules_fields_and_pointers_only(tmp_path: Path) -> None:
    result = report((Problem("value_invalid", "mass"), Problem("value_invalid", "mass")))
    result.conversions["g-to-kg"] += 2
    path = result.write(tmp_path, "run-1", 2)
    assert path == tmp_path / "ingestion/run-1/quality-2.json"
    document = json.loads(path.read_text(encoding="ascii"))
    assert document["quarantined_records"] == [
        {
            "locator": "/records/0",
            "archive_record_id": "urn:uuid:record",
            "problems": [{"rule": "value_invalid", "native": "mass"}],
        }
    ]
    assert document["conversions"] == {"g-to-kg": 2}
