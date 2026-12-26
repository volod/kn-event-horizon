"""Compare the forward plan with a Git revision, task by task.

Reviewers read which tasks left, arrived or changed instead of a raw plan diff.
"""

import subprocess
from dataclasses import dataclass
from pathlib import Path

from kn.quality.plan_integrity import PLAN_DOC
from kn.quality.plan_model import Task, parse_tasks
from kn.quality.record_index import RECORDS_DIR

DEFAULT_BRANCH = "main"


class PlanRevisionError(Exception):
    """The plan cannot be read at the requested revision."""


@dataclass(frozen=True)
class PlanChange:
    """Tasks that differ between two versions of the plan."""

    before: int
    after: int
    removed: list[Task]
    added: list[Task]
    changed: list[tuple[Task, list[str]]]


def _git(root: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise PlanRevisionError(result.stderr.strip() or f"git {' '.join(args)} failed")
    return result.stdout


def default_base(root: Path) -> str:
    """Return the commit where the current branch left the default branch."""
    return _git(root, "merge-base", "HEAD", DEFAULT_BRANCH).strip()


def _changed_fields(before: Task, after: Task) -> list[str]:
    names = [
        key
        for key in sorted(before.fields.keys() | after.fields.keys())
        if before.fields.get(key) != after.fields.get(key)
    ]
    if before.group != after.group:
        names.append("group")
    if before.optional != after.optional:
        names.append("optional")
    return names


def compare_plans(before_text: str, after_text: str) -> PlanChange:
    """Compare two plan texts by task ID."""
    before = {task.identifier: task for task in parse_tasks(before_text)}
    after = {task.identifier: task for task in parse_tasks(after_text)}
    changed = [
        (task, fields)
        for identifier, task in after.items()
        if identifier in before and (fields := _changed_fields(before[identifier], task))
    ]
    return PlanChange(
        before=len(before),
        after=len(after),
        removed=[task for identifier, task in before.items() if identifier not in after],
        added=[task for identifier, task in after.items() if identifier not in before],
        changed=changed,
    )


def _records(root: Path, identifier: str) -> str:
    directory = root / RECORDS_DIR
    names = sorted(path.name for path in directory.glob(f"[0-9][0-9][0-9][0-9]-*-{identifier}.md"))
    return ", ".join(str(RECORDS_DIR / name) for name in names) or "no record"


def _label(task: Task) -> str:
    optional = " (optional)" if task.optional else ""
    return f"{task.identifier}{optional} [{task.group}]"


def plan_diff_lines(root: Path, base: str | None = None) -> list[str]:
    """Render the task-level difference between the plan at BASE and the working tree."""
    revision = base or default_base(root)
    before_text = _git(root, "show", f"{revision}:{PLAN_DOC.as_posix()}")
    after_text = (root / PLAN_DOC).read_text(encoding="utf-8")
    change = compare_plans(before_text, after_text)
    lines = [f"plan diff against {revision}: tasks {change.before} -> {change.after}"]
    lines.append(f"removed ({len(change.removed)}):")
    lines += [f"  - {_label(task)}: {_records(root, task.identifier)}" for task in change.removed]
    lines.append(f"added ({len(change.added)}):")
    lines += [f"  + {_label(task)}" for task in change.added]
    lines.append(f"changed ({len(change.changed)}):")
    lines += [f"  ~ {_label(task)}: {', '.join(fields)}" for task, fields in change.changed]
    return lines
