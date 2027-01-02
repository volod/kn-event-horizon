"""The upgrade check: a candidate schema, its token format, and a failing suite."""

import json

import pytest

from kn.interchange.inventree.upgrade_report import (
    BLOCKED,
    COMPATIBLE_STATUS,
    SUITE_STATUS,
    TOKEN_STATUS,
    compare_candidate,
)
from tests.interchange.inventree.snapshot_edits import ROOT, edited, target

CHANGES = json.loads(
    (ROOT / "tests" / "fixtures" / "inventree" / "schema-changes.json").read_text(encoding="ascii")
)
TOKEN_V2 = "v2"


def _name(case: dict[str, object]) -> str:
    return str(case["name"])


def _report(
    after=None, *, token_after: str = TOKEN_V2, suite_passed: bool = True
) -> dict[str, object]:
    snapshot = target() if after is None else after
    return compare_candidate(
        ROOT,
        target(),
        snapshot,
        token_before=TOKEN_V2,
        token_after=token_after,
        suite_passed=suite_passed,
        suite_failures=() if suite_passed else ("the view-only token created a company",),
    )


def test_the_target_against_itself_is_compatible_and_the_suite_passes() -> None:
    report = _report()
    assert report["status"] == COMPATIBLE_STATUS
    assert report["schema_status"] == "matched"
    assert report["classification"] == "compatible"
    assert report["changes"] == []
    assert report["suite"] == {"passed": True, "failures": []}
    assert report["promotion"] == "allowed"
    # The report and `--json` keep the full digest; only the human line abbreviates it.
    assert report["digest"] == report["target_digest"] == target().digest
    assert len(report["digest"]) == 64


@pytest.mark.parametrize("case", CHANGES["planted"], ids=_name)
def test_a_fixture_candidate_reports_each_planted_change(case: dict[str, object]) -> None:
    report = _report(edited(case["after"]))  # type: ignore[arg-type]
    assert report["classification"] == case["classification"]
    rows = report["changes"]
    assert isinstance(rows, list)
    assert [[item["key"], item["change"]] for item in rows] == case["changes"]
    for item in rows:
        assert item["classification"]
        assert item["profile_fields"]
    if case["classification"] != "compatible":
        assert report["status"] == "schema_drift"
        assert report["promotion"] == BLOCKED
        assert report["profile_changes"]


def test_a_failing_suite_blocks_promotion() -> None:
    report = _report(suite_passed=False)
    assert report["status"] == SUITE_STATUS
    assert report["promotion"] == BLOCKED
    assert report["suite"]["passed"] is False  # type: ignore[index]


def test_a_token_format_change_blocks_promotion() -> None:
    report = _report(token_after="v1")
    assert report["status"] == TOKEN_STATUS
    assert report["token_changed"] is True
    assert report["promotion"] == BLOCKED
