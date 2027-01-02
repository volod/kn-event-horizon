"""Validate written dependency order, human prerequisites, and reviewed handoffs."""

from itertools import groupby

from kn.quality.plan_dependencies import prerequisites, task_id_list
from kn.quality.plan_model import AGENT_LANE, HUMAN_LANE, Task


def open_ancestors(task: Task, by_id: dict[str, Task]) -> set[str]:
    """Find the open tasks that a task needs directly or through another task."""
    pending = prerequisites(task)
    seen: set[str] = set()
    while pending:
        identifier = pending.pop()
        if identifier in seen or identifier not in by_id:
            continue
        seen.add(identifier)
        pending.extend(prerequisites(by_id[identifier]))
    return seen


def _prerequisite_order_findings(tasks: list[Task]) -> list[str]:
    positions = {task.identifier: index for index, task in enumerate(tasks)}
    by_id = {task.identifier: task for task in tasks}
    return [
        f"`{task.identifier}`: place prerequisite `{identifier}` before its dependent in the plan"
        for task in tasks
        for identifier in sorted(open_ancestors(task, by_id))
        if positions[identifier] > positions[task.identifier]
    ]


def _group_findings(tasks: list[Task]) -> list[str]:
    findings: list[str] = []
    seen: set[str] = set()
    by_id = {task.identifier: task for task in tasks}
    lane = [task for task in tasks if task.lane == AGENT_LANE]
    optional_seen = False
    for group, items in groupby(lane, key=lambda task: task.group):
        members = list(items)
        audit = members[-1]
        if group in seen:
            findings.append(f"`{group}`: delivery group must be contiguous")
        seen.add(group)
        findings.extend(_audit_findings(group, members, by_id))
        if optional_seen and not audit.optional:
            findings.append(f"`{group}`: agent task order must place required groups first")
        optional_seen |= audit.optional
    return findings


def _audit_findings(group: str, members: list[Task], by_id: dict[str, Task]) -> list[str]:
    findings: list[str] = []
    audit = members[-1]
    if not audit.is_group_audit:
        findings.append(f"`{group}`: end the group with its implementation audit")
    if any(task.optional != audit.optional for task in members):
        findings.append(f"`{group}`: separate required and optional delivery groups")
    missing = {task.identifier for task in members[:-1]} - open_ancestors(audit, by_id)
    if missing:
        findings.append(f"`{audit.identifier}`: audit must require {', '.join(sorted(missing))}")
    return findings


def _handoff_findings(tasks: list[Task]) -> list[str]:
    by_id = {task.identifier: task for task in tasks}
    findings: list[str] = []
    for task in tasks:
        if task.lane != AGENT_LANE:
            continue
        ancestors = open_ancestors(task, by_id)
        missing = set()
        for identifier in sorted(ancestors):
            producer = by_id[identifier]
            if producer.lane != AGENT_LANE or task.group == producer.group:
                continue
            audit = f"{producer.group}-implementation-audit"
            if audit not in ancestors:
                missing.add(audit)
        findings.extend(
            f"`{task.identifier}`: require producer audit `{audit}`" for audit in sorted(missing)
        )
    return findings


def human_prerequisites(task: Task, by_id: dict[str, Task]) -> set[str]:
    """Find the open human tasks anywhere on a task's prerequisite paths."""
    return {
        identifier
        for identifier in open_ancestors(task, by_id)
        if by_id[identifier].lane == HUMAN_LANE
    }


def _human_prerequisite_findings(task: Task, by_id: dict[str, Task]) -> list[str]:
    field = task.fields.get("human prerequisites")
    if task.lane != AGENT_LANE:
        if field is not None:
            return [f"`{task.identifier}`: Human prerequisites applies to agent tasks"]
        return []
    declared = [] if field is None else task_id_list(field)
    if declared is None or len(set(declared)) != len(declared):
        return [
            f"`{task.identifier}`: Human prerequisites must list comma-separated "
            "backticked task IDs without repeats"
        ]
    actual = set(declared)
    expected = human_prerequisites(task, by_id)
    return [
        f"`{task.identifier}`: Human prerequisites missing `{identifier}`"
        for identifier in sorted(expected - actual)
    ] + [
        f"`{task.identifier}`: Human prerequisites has unexpected `{identifier}`"
        for identifier in sorted(actual - expected)
    ]


def task_order_findings(tasks: list[Task]) -> list[str]:
    """Check written order, audit coverage and reviewed handoffs across lanes."""
    by_id = {task.identifier: task for task in tasks}
    return (
        _prerequisite_order_findings(tasks)
        + [finding for task in tasks for finding in _human_prerequisite_findings(task, by_id)]
        + _group_findings(tasks)
        + _handoff_findings(tasks)
    )
