"""The tier report lists slow tests that lack the heavy marker and never fails a session."""

from dataclasses import dataclass, field

from tests import tier_report
from tests.conftest import HEAVY_MARKER as CONFTEST_HEAVY_MARKER
from tests.tier_report import HEAVY_MARKER, HEAVY_SECONDS, TierReport


@dataclass
class _Report:
    nodeid: str
    duration: float
    when: str = "call"
    keywords: dict[str, object] = field(default_factory=dict)


def test_only_slow_calls_without_the_marker_are_listed() -> None:
    report = TierReport()
    report.record(_Report("tests/a.py::fast", HEAVY_SECONDS - 0.1))
    report.record(_Report("tests/a.py::marked", HEAVY_SECONDS + 5, keywords={HEAVY_MARKER: 1}))
    report.record(_Report("tests/a.py::slow_setup", HEAVY_SECONDS + 5, when="setup"))
    report.record(_Report("tests/b.py::slow", HEAVY_SECONDS))
    report.record(_Report("tests/a.py::slower", HEAVY_SECONDS + 2.5))

    assert report.lines() == [
        f"{HEAVY_SECONDS + 2.5:6.1f}s tests/a.py::slower",
        f"{HEAVY_SECONDS:6.1f}s tests/b.py::slow",
    ]


def test_the_report_and_the_selection_use_the_same_marker() -> None:
    assert HEAVY_MARKER == CONFTEST_HEAVY_MARKER


def test_only_a_single_process_run_reports_timings() -> None:
    # Parallel workers stretch each other's calls past the threshold.
    assert tier_report.single_process(None) and tier_report.single_process(0)
    assert not tier_report.single_process(4)
