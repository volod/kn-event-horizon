"""GitHub Actions runs only the lightweight gate; local-only tests stay on the development host."""

import shlex
from typing import Any

import yaml

from tests.conftest import (
    COVERAGE_SELECTION,
    DEV_SELECTION,
    HEAVY_SELECTION,
    UNIT_SELECTION,
)
from tests.deploy.make_dry_run import ROOT, dry_run, pytest_commands

WORKFLOW = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
GITHUB_TARGET = "ci-github"


def _jobs() -> dict[str, Any]:
    jobs = WORKFLOW["jobs"]
    assert isinstance(jobs, dict) and jobs
    return jobs


def _run_commands() -> list[str]:
    return [step["run"] for job in _jobs().values() for step in job["steps"] if "run" in step]


def _pytest_selections(target: str) -> list[str]:
    """The -m expression of every pytest command that make would run for the target."""
    return [
        options[options.index("-m") + 1] if "-m" in options else ""
        for options in pytest_commands(target)
    ]


def test_no_github_job_starts_a_service_or_a_job_container() -> None:
    for name, job in _jobs().items():
        assert "services" not in job, name
        assert "container" not in job, name


def test_github_jobs_run_only_the_locked_install_and_the_github_gate() -> None:
    for command in _run_commands():
        words = shlex.split(command)
        assert words[:2] in (["uv", "sync"], ["make", GITHUB_TARGET]), command


def test_the_github_gate_runs_only_the_lightweight_unit_tests() -> None:
    assert _pytest_selections(GITHUB_TARGET) == [UNIT_SELECTION]


def test_the_development_gate_adds_the_integration_tests_that_are_not_heavy() -> None:
    assert _pytest_selections("ci-dev") == [UNIT_SELECTION, DEV_SELECTION]
    assert _pytest_selections("test-integration") == [DEV_SELECTION]
    assert _pytest_selections("test-heavy") == [HEAVY_SELECTION]


def test_group_history_runs_once_and_release_requires_the_local_adapter() -> None:
    assert _pytest_selections("ci-local") == [UNIT_SELECTION, DEV_SELECTION, HEAVY_SELECTION]
    release = dry_run("ci-release")
    assert "tests.task_gate --group" in release
    assert release.rstrip().endswith("release-heavy=75 test-inventree=25")
    assert _pytest_selections("release-heavy") == ["heavy and not inventree"]
    assert _pytest_selections("test-inventree") == ["inventree"]
    assert "--require-runs=live" in pytest_commands("test-inventree")[0]


def test_task_runs_only_selected_cases_and_units_do_not_start_a_service() -> None:
    assert _pytest_selections("ci-task") == []
    assert _pytest_selections("task-unit") == [UNIT_SELECTION]
    assert _pytest_selections("task-local") == ["not heavy"]
    for target in ("task-unit", "task-local"):
        (options,) = pytest_commands(target)
        assert "@$TASK_LIST" in options and "--require-runs=task" in options


def test_coverage_measures_the_unit_and_integration_tests_together() -> None:
    assert _pytest_selections("coverage") == [COVERAGE_SELECTION]
    assert _pytest_selections("quality") == [COVERAGE_SELECTION]
