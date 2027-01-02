"""Summarize the forward plan, or print the brief of one task."""

import argparse
import logging
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from kn.quality.full_suite import status_line
from kn.quality.host import GIB, is_weak, total_memory
from kn.quality.plan_brief import UnknownTaskError, task_brief
from kn.quality.plan_dependencies import prerequisites
from kn.quality.plan_design import design_review_line, design_reviews
from kn.quality.plan_diff import PlanRevisionError, plan_diff_lines
from kn.quality.plan_integrity import PLAN_DOC, integrity_findings
from kn.quality.plan_model import (
    AGENT_LANE,
    HUMAN_LANE,
    PLAN_LANES,
    Task,
    read_tasks,
)
from kn.quality.plan_order import open_ancestors
from kn.quality.plan_prompt import task_prompt
from kn.quality.project_root import discover_project_root

_LOG = logging.getLogger(__name__)


INVALID_PLAN_MESSAGE = "plan is invalid; run make lint-spec-plan"


def _next_task(tasks: list[Task], lane: str, weak_host: bool, waiting: bool = False) -> Task | None:
    candidates = (
        task for task in tasks if task.lane == lane and bool(prerequisites(task)) == waiting
    )
    # The agent document order already follows audited delivery groups. A weak computer gets the
    # tasks that need a strong one last.
    return min(
        candidates,
        key=lambda task: (weak_host and task.needs_strong_host, task.optional),
        default=None,
    )


def _waiting_note(task: Task, tasks: list[Task]) -> str:
    needed = open_ancestors(task, {other.identifier: other for other in tasks})
    # The plan check puts every prerequisite before its dependents, so the first one is ready.
    first = next(other for other in tasks if other.identifier in needed)
    return f"waits for {len(needed)} open task(s), first {first.identifier}"


def _lane_priority(tasks: list[Task], lane: str, weak_host: bool) -> str:
    ready = _next_task(tasks, lane, weak_host)
    task = ready or _next_task(tasks, lane, weak_host, waiting=True)
    if task is None:
        return "none"
    optional = " (optional)" if task.optional else ""
    optional += " (needs a strong computer)" if weak_host and task.needs_strong_host else ""
    group = task.serves if lane == HUMAN_LANE and task.serves else task.group
    note = "" if ready else f"; {_waiting_note(task, tasks)}"
    return f"{task.identifier}{optional} [{group}]{note}"


def _host_line(tasks: list[Task], memory: int | None) -> str:
    size = "unknown memory" if memory is None else f"{memory / GIB:.1f} GiB"
    strength = "weak" if is_weak(memory) else "strong"
    waiting = sum(task.needs_strong_host for task in tasks)
    return f"computer: {strength}, {size}; tasks that need a strong one: {waiting}"


def _prompt_lines(tasks: list[Task], weak_host: bool) -> list[str]:
    lines: list[str] = []
    for lane in PLAN_LANES:
        task = _next_task(tasks, lane, weak_host)
        if task is not None:
            lines += ["", f"next {lane.lower()} prompt:", task_prompt(task.identifier, lane)]
        elif waiting := _next_task(tasks, lane, weak_host, waiting=True):
            lines += [
                "",
                f"next {lane.lower()} prompt: none yet, {waiting.identifier} "
                f"{_waiting_note(waiting, tasks)}",
            ]
    return lines


def summary_lines(
    project_root: Path, memory: int | None = None, data_dir: Path | None = None
) -> list[str]:
    """Render lane counts, lane priority and next-task prompts after validating the plan.

    `memory` is the total memory of the computer in bytes; an unknown size holds no task back.
    """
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
    lines.append(f"tasks from discovered work: {sum(task.is_discovered for task in tasks)}")
    if reviews := design_reviews(tasks):
        lines.append(design_review_line(reviews))
    lines += [status_line(project_root, data_dir), _host_line(tasks, memory)]
    weak_host = is_weak(memory)
    lines.append(f"priority agent task: {_lane_priority(tasks, AGENT_LANE, weak_host)}")
    lines.append(f"priority human task: {_lane_priority(tasks, HUMAN_LANE, weak_host)}")
    return lines + _prompt_lines(tasks, weak_host)


def _print_brief(project_root: Path, identifier: str, data_dir: Path | None) -> int:
    try:
        brief = task_brief(project_root, identifier, data_dir)
    except UnknownTaskError as error:
        _LOG.error("ERROR: %s", error)
        return 1
    # The brief is the output of the command, so it can be piped, unlike log messages.
    sys.stdout.write(f"{brief}\n")
    return 0


def _print_prompt(project_root: Path, lane: str) -> int:
    if integrity_findings(project_root):
        _LOG.error("ERROR: %s", INVALID_PLAN_MESSAGE)
        return 1
    tasks = read_tasks(project_root / PLAN_DOC)
    weak_host = is_weak(total_memory())
    task = _next_task(tasks, lane, weak_host)
    if task is None:
        priority = _lane_priority(tasks, lane, weak_host)
        _LOG.error("ERROR: no ready %s task: %s", lane.lower(), priority)
        return 1
    # The prompt is the output of the command, so it can be passed to an agent CLI.
    sys.stdout.write(f"{task_prompt(task.identifier, lane)}\n")
    return 0


def _print_diff(project_root: Path, base: str | None) -> int:
    try:
        lines = plan_diff_lines(project_root, base)
    except PlanRevisionError as error:
        _LOG.error("ERROR: %s", error)
        return 1
    sys.stdout.write("".join(f"{line}\n" for line in lines))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Print plan status, a task brief, a plan diff or the next task prompt."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="summarize the forward implementation plan")
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--data-dir", type=Path, help="default: .data in the project root")
    commands = parser.add_subparsers(dest="command")
    task = commands.add_parser("task", help="print one open task with the context to start it")
    task.add_argument("identifier", metavar="ID", help="task ID from its plan heading")
    prompt = commands.add_parser("prompt", help="print the session prompt for the next task")
    prompt.add_argument(
        "lane", nargs="?", default=AGENT_LANE.lower(), choices=[lane.lower() for lane in PLAN_LANES]
    )
    diff = commands.add_parser("diff", help="list tasks removed, added and changed since BASE")
    diff.add_argument("base", nargs="?", default=None, help="Git revision; default: branch start")
    args = parser.parse_args(argv)
    root = args.root.resolve() if args.root else discover_project_root()
    if args.command == "task":
        return _print_brief(root, args.identifier, args.data_dir)
    if args.command == "diff":
        return _print_diff(root, args.base)
    if args.command == "prompt":
        return _print_prompt(root, args.lane.upper())
    lines = summary_lines(root, total_memory(), args.data_dir)
    for line in lines:
        _LOG.info("%s", line)
    return 1 if lines == [INVALID_PLAN_MESSAGE] else 0


if __name__ == "__main__":
    raise SystemExit(main())
