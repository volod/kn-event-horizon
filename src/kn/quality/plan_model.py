"""Parsers for the capability registry and forward implementation plan."""

import re
from dataclasses import dataclass, field
from pathlib import Path

from kn.quality.markdown_fences import without_fences

REGISTRY_HEADING = "## Capability Registry"
PLAN_SECTION = "Implementation Tasks"
AGENT_LANE = "AGENT"
HUMAN_LANE = "HUMAN"
PLAN_LANES = (AGENT_LANE, HUMAN_LANE)
MODEL_STAGE = "MODEL"
DELIVERY_STAGE = "DELIVERY"
EXECUTION_STAGES = (MODEL_STAGE, DELIVERY_STAGE)
STRONG_HOST = "STRONG"
"""Value of the `Host` field: the task needs a computer that `kn.quality.host` does not call weak."""

_ROW = re.compile(r"^\|(?P<cells>.+)\|\s*$")
_CAPABILITY = re.compile(r"^`(?P<id>[a-z0-9-]+)`$")
_SECTION = re.compile(r"^## (?P<title>.+?)\s*$")
_GROUP = re.compile(r"^### .+ -- `(?P<id>[a-z0-9-]+)`\s*$")
_TASK = re.compile(r"^#### (?P<id>[a-z0-9][a-z0-9-]*)(?P<optional> \(optional\))?\s*$")
_FIELD = re.compile(r"^- (?P<key>[A-Za-z][A-Za-z -]+):\s*(?P<value>.*)$")
_SERVES = re.compile(r"^`(?P<id>[a-z0-9-]+)`(?:\s|$)")


@dataclass(frozen=True, slots=True)
class Capability:
    """One product capability and its delivery contract."""

    identifier: str
    status: str
    evaluation: str
    implementation: str


@dataclass(slots=True)
class Task:
    """One forward task and the metadata used to schedule it."""

    identifier: str
    section: str
    group: str
    optional: bool
    fields: dict[str, str] = field(default_factory=dict)

    @property
    def lane(self) -> str:
        return self.fields.get("lane", AGENT_LANE)

    @property
    def serves(self) -> str | None:
        """Return the capability id declared by the task."""
        value = self.fields.get("serves", "")
        matched = _SERVES.match(value)
        return matched.group("id") if matched else None

    @property
    def agent_status(self) -> str | None:
        """Return the normalized execution status when present."""
        value = self.fields.get("agent status")
        return value.strip().upper() if value else None

    @property
    def is_group_audit(self) -> bool:
        """Report whether the task is the closing audit of its delivery group."""
        return self.identifier == f"{self.group}-implementation-audit"

    @property
    def is_discovered(self) -> bool:
        """Report whether the task resolves findings of earlier work."""
        return "discovered in" in self.fields

    @property
    def needs_strong_host(self) -> bool:
        return self.fields.get("host") == STRONG_HOST

    @property
    def execution_stage(self) -> str:
        """Describe the type of work independently of its scheduling priority."""
        return self.fields.get("execution stage", DELIVERY_STAGE).strip().upper()


def _cells(line: str) -> list[str] | None:
    matched = _ROW.match(line.strip())
    return [cell.strip() for cell in matched.group("cells").split("|")] if matched else None


def read_registry(spec: Path) -> list[Capability]:
    """Read capability rows in their declared implementation order."""
    capabilities: list[Capability] = []
    inside_registry = False
    for line in without_fences(spec.read_text(encoding="utf-8")).split("\n"):
        if line.startswith("## "):
            inside_registry = line.strip() == REGISTRY_HEADING
            continue
        cells = _cells(line) if inside_registry else None
        if not cells or len(cells) < 5:
            continue
        identifier = _CAPABILITY.match(cells[1])
        if identifier:
            capabilities.append(
                Capability(
                    identifier=identifier.group("id"),
                    status=cells[2],
                    evaluation=cells[3],
                    implementation=cells[4],
                )
            )
    return capabilities


def _plan_content(content: str) -> str:
    """Join the wrapped prerequisite lists of the text outside fenced code."""
    return re.sub(
        r"(?m)^- (?:Requires|Human prerequisites):[^\n]*(?:\n  [^\n]+)+",
        lambda match: " ".join(line.strip() for line in match.group().splitlines()),
        without_fences(content),
    )


def read_tasks(plan: Path) -> list[Task]:
    """Read tasks in document order with their lane, group, and metadata."""
    return parse_tasks(plan.read_text(encoding="utf-8"))


def parse_tasks(content: str) -> list[Task]:
    """Parse tasks from plan text, such as a revision read from Git."""
    tasks: list[Task] = []
    section = ""
    group = ""
    current: Task | None = None
    for line in _plan_content(content).split("\n"):
        section_match = _SECTION.match(line)
        if section_match and not line.startswith("###"):
            section = section_match.group("title")
            group = ""
            current = None
            continue
        group_match = _GROUP.match(line)
        if group_match:
            group = group_match.group("id")
            current = None
            continue
        task_match = _TASK.match(line)
        if task_match:
            current = Task(
                identifier=task_match.group("id"),
                section=section,
                group=group,
                optional=bool(task_match.group("optional")),
            )
            tasks.append(current)
            continue
        field_match = _FIELD.match(line)
        if field_match and current is not None:
            key = field_match.group("key").strip().lower()
            current.fields.setdefault(key, field_match.group("value").strip())
    return tasks
