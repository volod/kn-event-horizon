"""Pytest plugin: report tests that ran long enough for the heavy marker but do not carry it.

The development tier (make ci-dev) leaves out heavy tests, so a slow test without the marker makes
that tier slower for everyone. Timings depend on the host, so the report never fails a session; it
lists the tests and their call time at the end of the run.

Parallel workers share the CPUs and the database server, which stretches every call, so only a
run in one process reports: check the tiers with PYTEST_WORKERS=0.
"""

from dataclasses import dataclass, field
from typing import Protocol

import pytest

HEAVY_MARKER = "heavy"
HEAVY_SECONDS = 10.0
TITLE = f"tests that took {HEAVY_SECONDS:.0f} s or more without the {HEAVY_MARKER} marker"


class _Report(Protocol):
    nodeid: str
    when: str
    duration: float
    keywords: dict[str, object]


@dataclass
class TierReport:
    """Collects the call phase of slow tests that lack the heavy marker."""

    slow: dict[str, float] = field(default_factory=dict)

    def record(self, report: _Report) -> None:
        if report.when != "call" or report.duration < HEAVY_SECONDS:
            return
        if HEAVY_MARKER not in report.keywords:
            self.slow[report.nodeid] = report.duration

    def lines(self) -> list[str]:
        ordered = sorted(self.slow.items(), key=lambda item: (-item[1], item[0]))
        return [f"{seconds:6.1f}s {nodeid}" for nodeid, seconds in ordered]

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        self.record(report)

    def pytest_terminal_summary(self, terminalreporter: pytest.TerminalReporter) -> None:
        if not self.slow:
            return
        terminalreporter.write_sep("-", TITLE)
        for line in self.lines():
            terminalreporter.write_line(line)
        terminalreporter.write_line(
            f"Mark each with @pytest.mark.{HEAVY_MARKER}, or make it faster "
            "(docs/guide/development.md#quality-workflows)."
        )


def single_process(numprocesses: object) -> bool:
    """Whether the run has no pytest-xdist workers (no -n, -n 0, or xdist disabled)."""
    return not numprocesses


def pytest_configure(config: pytest.Config) -> None:
    # pytest-xdist resolves -n auto before pytest_configure; workers never report.
    if single_process(getattr(config.option, "numprocesses", None)):
        config.pluginmanager.register(TierReport(), "kn-tier-report")
