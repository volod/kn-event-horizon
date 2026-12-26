"""Keep the product specification and forward plan as one coherent account."""

import argparse
import logging
import re
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path

from kn.quality.markdown_fences import without_fences
from kn.quality.plan_dependencies import dependency_findings
from kn.quality.plan_model import (
    AGENT_LANE,
    EXECUTION_STAGES,
    HUMAN_LANE,
    PLAN_LANES,
    PLAN_SECTION,
    STRONG_HOST,
    Capability,
    Task,
    read_registry,
    read_tasks,
)
from kn.quality.plan_order import task_order_findings
from kn.quality.project_root import discover_project_root

_LOG = logging.getLogger(__name__)

SPEC_DOC = Path("docs/design/spec.md")
PLAN_DOC = Path("docs/impl/plan.md")
SHIPPED = "shipped"
PLANNED = "planned"
VALID_CAPABILITY_STATUSES = (SHIPPED, PLANNED)
AGENT_STATUSES = ("CLEAR", "RUN NEEDED")
HUMAN_STATUSES = ("BLOCKED BY HUMAN", "HUMAN-GATED")
REQUIRED_FIELDS = (
    "serves",
    "agent status",
    "dependencies",
    "user-visible outcome",
    "scope boundary",
    "data and artifact paths",
    "execution path",
    "acceptance gates",
    "documentation target",
)

_LINK = re.compile(r"\[[^\]]+\]\([^)]+\)")
_HISTORY_WORD = re.compile(r"\b(done|delivered|implemented)\b", re.IGNORECASE)
_ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_TASK_HEADING = re.compile(r"^#### ")
_VALID_TASK_HEADING = re.compile(r"^#### [a-z0-9][a-z0-9-]*(?: \(optional\))?\s*$")


def _registry_findings(capabilities: list[Capability], tasks: list[Task]) -> list[str]:
    findings: list[str] = []
    seen: set[str] = set()
    served = {task.serves for task in tasks}
    for capability in capabilities:
        where = f"{SPEC_DOC}: `{capability.identifier}`"
        if capability.identifier in seen:
            findings.append(f"{where}: listed twice in the capability registry")
        seen.add(capability.identifier)
        if capability.status not in VALID_CAPABILITY_STATUSES:
            findings.append(
                f"{where}: status '{capability.status}' is not one of {VALID_CAPABILITY_STATUSES}"
            )
        if not capability.evaluation or capability.evaluation == "-":
            findings.append(f"{where}: no evaluation declares how the capability is known")
        if capability.status == SHIPPED and not _LINK.search(capability.implementation):
            findings.append(f"{where}: shipped but has no current-documentation link")
        if capability.status == PLANNED and capability.identifier not in served:
            findings.append(f"{where}: planned but no forward task serves it")
    return findings


def _task_identity_findings(task: Task, known: set[str], identifiers: set[str]) -> list[str]:
    where = f"{PLAN_DOC}: `{task.identifier}`"
    findings: list[str] = []
    if task.identifier in identifiers:
        findings.append(f"{where}: task id is duplicated")
    identifiers.add(task.identifier)
    if task.section != PLAN_SECTION:
        findings.append(f"{where}: task is outside the implementation sequence")
    if task.lane not in PLAN_LANES:
        findings.append(f"{where}: Lane must be AGENT or HUMAN")
    if not task.group:
        findings.append(f"{where}: task has no capability group")
    if task.serves is None:
        findings.append(f"{where}: no valid `Serves` capability id")
    elif task.serves not in known:
        findings.append(f"{where}: serves unregistered capability `{task.serves}`")
    return findings


def _task_metadata_findings(task: Task) -> list[str]:
    where = f"{PLAN_DOC}: `{task.identifier}`"
    findings = [
        f"{where}: missing non-empty `{field.title()}` field"
        for field in REQUIRED_FIELDS
        if not task.fields.get(field)
    ]
    if task.execution_stage not in EXECUTION_STAGES:
        findings.append(f"{where}: execution stage must be MODEL or DELIVERY")
    if task.fields.get("host", STRONG_HOST) != STRONG_HOST:
        findings.append(f"{where}: Host can only be {STRONG_HOST}")
    return findings


def _task_status_findings(task: Task) -> list[str]:
    allowed_by_lane = {
        AGENT_LANE: AGENT_STATUSES,
        HUMAN_LANE: HUMAN_STATUSES,
    }
    allowed = allowed_by_lane.get(task.lane, ())
    if task.agent_status is None or task.agent_status in allowed:
        return []
    where = f"{PLAN_DOC}: `{task.identifier}`"
    return [f"{where}: status '{task.agent_status}' is invalid in the {task.lane} lane"]


def _task_findings(capabilities: list[Capability], tasks: list[Task]) -> list[str]:
    findings: list[str] = []
    known = {capability.identifier for capability in capabilities}
    identifiers: set[str] = set()
    for task in tasks:
        findings.extend(_task_identity_findings(task, known, identifiers))
        findings.extend(_task_metadata_findings(task))
        findings.extend(_task_status_findings(task))
    return findings


def _optional_order_findings(tasks: list[Task], lane: str) -> list[str]:
    findings: list[str] = []
    by_group: dict[str, list[Task]] = defaultdict(list)
    for task in tasks:
        if task.lane == lane:
            group = (task.serves or task.group) if lane == HUMAN_LANE else task.group
            by_group[group].append(task)
    for group, group_tasks in by_group.items():
        optional_seen = False
        for task in group_tasks:
            if optional_seen and not task.optional:
                findings.append(
                    f"{PLAN_DOC}: required task `{task.identifier}` follows optional work "
                    f"in `{group}`"
                )
            optional_seen = optional_seen or task.optional
    return findings


def _order_findings(tasks: list[Task]) -> list[str]:
    findings = [finding for lane in PLAN_LANES for finding in _optional_order_findings(tasks, lane)]
    findings.extend(f"{PLAN_DOC}: {finding}" for finding in task_order_findings(tasks))
    return findings


def _plan_text_findings(plan: Path) -> list[str]:
    findings: list[str] = []
    lines = without_fences(plan.read_text(encoding="utf-8")).split("\n")
    for number, line in enumerate(lines, 1):
        if _TASK_HEADING.match(line) and not _VALID_TASK_HEADING.match(line):
            findings.append(f"{PLAN_DOC}:{number}: malformed task heading")
        if _HISTORY_WORD.search(line) or _ISO_DATE.search(line):
            findings.append(f"{PLAN_DOC}:{number}: forward plan contains history or a date")
    if f"## {PLAN_SECTION}" not in lines:
        findings.append(f"{PLAN_DOC}: missing required section '{PLAN_SECTION}'")
    return findings


def integrity_findings(project_root: Path) -> list[str]:
    """Return every disagreement in the specification-plan contract."""
    spec = project_root / SPEC_DOC
    plan = project_root / PLAN_DOC
    if not spec.is_file() or not plan.is_file():
        missing = [
            str(path) for path in (SPEC_DOC, PLAN_DOC) if not (project_root / path).is_file()
        ]
        return [f"missing required document: {path}" for path in missing]
    capabilities = read_registry(spec)
    if not capabilities:
        return [f"{SPEC_DOC}: no capability registry rows found"]
    tasks = read_tasks(plan)
    return (
        _registry_findings(capabilities, tasks)
        + _task_findings(capabilities, tasks)
        + [f"{PLAN_DOC}: {finding}" for finding in dependency_findings(tasks)]
        + _order_findings(tasks)
        + _plan_text_findings(plan)
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run the integrity gate."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="check specification and plan integrity")
    parser.add_argument("--root", type=Path, default=None)
    args = parser.parse_args(argv)
    root = args.root.resolve() if args.root else discover_project_root()
    findings = integrity_findings(root)
    for finding in findings:
        _LOG.error("ERROR: %s", finding)
    _LOG.info("[spec-plan] %d finding(s)", len(findings))
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
