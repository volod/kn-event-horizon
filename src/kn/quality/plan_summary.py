"""Summarize the forward plan, or print the brief of one task."""

import argparse
import logging
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from kn.quality.plan_brief import UnknownTaskError, task_brief
from kn.quality.plan_dependencies import prerequisites
from kn.quality.plan_integrity import PLAN_DOC, integrity_findings
from kn.quality.plan_model import (
    AGENT_LANE,
    HUMAN_LANE,
    Task,
    read_tasks,
)
from kn.quality.project_root import discover_project_root

_LOG = logging.getLogger(__name__)


INVALID_PLAN_MESSAGE = "plan is invalid; run make lint-spec-plan"


def _lane_priority(tasks: list[Task], lane: str) -> str:
    lane_tasks = [task for task in tasks if task.lane == lane]
    candidates = (task for task in lane_tasks if not prerequisites(task))
    # The agent document order already follows audited delivery groups.
    task = min(
        candidates,
        key=lambda task: task.optional,
        default=None,
    )
    if task is None:
        return "all waiting on prerequisites" if lane_tasks else "none"
    optional = " (optional)" if task.optional else ""
    group = task.serves if lane == HUMAN_LANE and task.serves else task.group
    return f"{task.identifier}{optional} [{group}]"


def summary_lines(project_root: Path) -> list[str]:
    """Render lane counts and priority among tasks without open task prerequisites after validating the plan."""
    if integrity_findings(project_root):
        return [INVALID_PLAN_MESSAGE]

    tasks = read_tasks(project_root / PLAN_DOC)
    status_counts = Counter(task.agent_status for task in tasks)
    lines = [
        f"tasks: {len(tasks)}",
        f"agent lane: {sum(task.lane == AGENT_LANE for task in tasks)}",
        f"human lane: {sum(task.lane == HUMAN_LANE for task in tasks)}",
    ]
    human_blocked = sum("human prerequisites" in task.fields for task in tasks)
    lines.append(f"agent tasks with human prerequisites: {human_blocked}")
    if status_counts:
        rendered = ", ".join(
            f"{status}={count}" for status, count in sorted(status_counts.items()) if status
        )
        lines.append(f"statuses: {rendered}")
    stages = Counter(task.execution_stage for task in tasks)
    lines.append(
        "execution stages: "
        + ", ".join(f"{stage}={count}" for stage, count in sorted(stages.items()))
    )
    lines.append(f"priority agent task: {_lane_priority(tasks, AGENT_LANE)}")
    lines.append(f"priority human task: {_lane_priority(tasks, HUMAN_LANE)}")
    return lines


def _print_brief(project_root: Path, identifier: str) -> int:
    try:
        brief = task_brief(project_root, identifier)
    except UnknownTaskError as error:
        _LOG.error("ERROR: %s", error)
        return 1
    # The brief is the output of the command, so it can be piped, unlike log messages.
    sys.stdout.write(f"{brief}\n")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Print plan status, or one task brief, for maintainers and agents."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="summarize the forward implementation plan")
    parser.add_argument("--root", type=Path, default=None)
    commands = parser.add_subparsers(dest="command")
    task = commands.add_parser("task", help="print one open task with the context to start it")
    task.add_argument("identifier", metavar="ID", help="task ID from its plan heading")
    args = parser.parse_args(argv)
    root = args.root.resolve() if args.root else discover_project_root()
    if args.command == "task":
        return _print_brief(root, args.identifier)
    lines = summary_lines(root)
    for line in lines:
        _LOG.info("%s", line)
    return 1 if lines == [INVALID_PLAN_MESSAGE] else 0


if __name__ == "__main__":
    raise SystemExit(main())
