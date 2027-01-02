"""Print one open plan task with the context needed to start it."""

import re
from dataclasses import dataclass
from difflib import get_close_matches
from pathlib import Path

from kn.quality.doc_links import link_targets
from kn.quality.full_suite import AUDIT_COMMAND, is_covered
from kn.quality.host import is_weak, total_memory
from kn.quality.markdown_sections import Section, read_sections
from kn.quality.plan_dependencies import prerequisites
from kn.quality.plan_design import design_review_line, design_reviews
from kn.quality.plan_integrity import PLAN_DOC, SPEC_DOC, integrity_findings
from kn.quality.plan_model import PLAN_SECTION, Task, read_tasks
from kn.quality.record_index import RECORDS_DIR, next_sequence, record_sequences

SPEC_TEXT_LIMIT = 10_000
"""Characters above which a specification section with subsections is outlined, not printed."""

_LANE_LEVEL = 2
_GROUP_LEVEL = 3
_TASK_LEVEL = 4
_SERVES_FIELD = re.compile(r"^- Serves:[^\n]*(?:\n  [^\n]+)*", re.MULTILINE)


class UnknownTaskError(LookupError):
    """The plan has no open task with the requested ID."""


@dataclass(frozen=True, slots=True)
class _Plan:
    root: Path
    tasks: list[Task]
    sections: list[Section]

    def section(self, task: Task) -> Section:
        """Return the plan text of one task."""
        return next(
            section
            for section in self.sections
            if section.level == _TASK_LEVEL and section.title.split()[:1] == [task.identifier]
        )

    def rules(self) -> str:
        """Return the plan text between the title and the first task section."""
        title = self.sections[0]
        first = next((section for section in self.sections if section.title == PLAN_SECTION), None)
        if first is None:
            return _body(title.lead)
        return _body("\n".join(title.text.split("\n")[: first.start - title.start]))

    def introductions(self, task: Task) -> list[str]:
        """Return the text that the enclosing lane and group headings put before their tasks."""
        start = self.section(task).start
        found = []
        for level in (_LANE_LEVEL, _GROUP_LEVEL):
            above = [item for item in self.sections if item.level == level and item.start < start]
            found += [text for text in (_body(item.lead) for item in above[-1:]) if text]
        return found

    def entry(self, task: Task) -> str:
        """Describe one task on a line."""
        optional = " (optional)" if task.optional else ""
        waiting = ", ".join(f"`{identifier}`" for identifier in prerequisites(task))
        requires = f"; requires {waiting}" if waiting else ""
        where = _where(PLAN_DOC, self.section(task))
        return f"- `{task.identifier}`{optional}: {task.agent_status}, {where}{requires}"


def _body(text: str) -> str:
    """Drop the heading line of a section."""
    return text.partition("\n")[2].strip()


def _where(document: Path, section: Section) -> str:
    return f"{document.as_posix()}:{section.start}-{section.end}"


def _find_task(tasks: list[Task], identifier: str) -> Task:
    for task in tasks:
        if task.identifier == identifier:
            return task
    close = get_close_matches(identifier, [task.identifier for task in tasks])
    hint = f"; close matches: {', '.join(close)}" if close else ""
    raise UnknownTaskError(f"no open task `{identifier}` in {PLAN_DOC}{hint}")


def _group_block(plan: _Plan, task: Task) -> str:
    members = [member for member in plan.tasks if member.group == task.group]
    lines = [f"## Delivery group `{task.group}`", ""]
    for introduction in plan.introductions(task):
        lines += [introduction, ""]
    lines += [plan.entry(member) for member in members]
    if task.is_group_audit:
        lines.append("\nThis task audits the group. Its other open tasks in full:")
        lines += [f"\n{plan.section(member).text}" for member in members if member is not task]
    return "\n".join(lines)


def _dependency_block(plan: _Plan, task: Task) -> str:
    required = prerequisites(task)
    quoted = f"`{task.identifier}`"
    dependents = [other for other in plan.tasks if task.identifier in prerequisites(other)]
    waiting = [
        f"`{other.identifier}`"
        for other in plan.tasks
        if quoted in other.fields.get("human prerequisites", "")
    ]
    lines = ["## Dependencies", "", "Open tasks this one requires:"]
    lines += [plan.entry(other) for other in plan.tasks if other.identifier in required] or [
        "- none; check the external inputs in its `Dependencies` field"
    ]
    lines.append("\nTasks that require this one; update their `Requires` on acceptance:")
    lines += [plan.entry(other) for other in dependents] or ["- none"]
    if waiting:
        lines.append(f"\nListed under `Human prerequisites` of: {', '.join(waiting)}")
    return "\n".join(lines)


def _document(root: Path, target: str) -> tuple[Path, str]:
    """Resolve a link in the plan to a project-relative document and its anchor."""
    path, _, anchor = target.partition("#")
    source = root / PLAN_DOC
    resolved = (source.parent / path).resolve() if path else source
    return resolved.relative_to(root, walk_up=True), anchor


def _specification_block(root: Path, target: str | None) -> str:
    if target is None:
        return f"## Specification\n\n`Serves` links no section; find it in {SPEC_DOC}."
    document, anchor = _document(root, target)
    path = root / document
    sections = read_sections(path) if path.is_file() else []
    position = next((i for i, item in enumerate(sections) if item.anchor == anchor), None)
    if position is None:
        return f"## Specification\n\nNot found: {target}. Run `make lint-doc-links`."
    section = sections[position]
    heading = f"## Specification ({_where(document, section)})"
    below = [item for item in sections[position + 1 :] if item.start <= section.end]
    if len(section.text) <= SPEC_TEXT_LIMIT or not below:
        return f"{heading}\n\n{section.text}"
    outline = [
        f"{'  ' * (item.level - section.level - 1)}- {item.title} ({_where(document, item)})"
        for item in below
    ]
    note = "The section is long. Read the subsections that the task needs:"
    return "\n".join([heading, "", section.lead, "", note, "", *outline])


def _links_block(root: Path, targets: list[str]) -> str:
    names = []
    for target in targets:
        document, anchor = _document(root, target)
        names.append(f"- {document.as_posix()}{f'#{anchor}' if anchor else ''}")
    return "\n".join(
        ["## Other project links in the task", "", *(dict.fromkeys(names) or ["- none"])]
    )


def _record_block(root: Path, task: Task) -> str:
    suffix = f"-{task.serves or task.group}-{task.identifier}.md"
    existing = [name for name in record_sequences(root) if name[4:] == suffix]
    if existing:
        return f"## Task record\n\nContinue the existing record: {RECORDS_DIR / existing[-1]}"
    return f"## Task record\n\nNext unused name: {RECORDS_DIR / (next_sequence(root) + suffix)}"


def _test_block(root: Path, task: Task, data_dir: Path | None) -> str:
    """Say which test runs the task needs beyond the checks of its own change."""
    lines = []
    if task.is_group_audit:
        lines.append(
            "- Do the direction check first, so that the full tests cover only what stays."
        )
        lines.append(f"- This milestone audit then needs `{AUDIT_COMMAND}` on the audited content.")
        if is_covered(root, data_dir):
            lines.append("- The recorded pass covers the current content, so the gate reuses it.")
    else:
        lines.append("- `make ci-task` once at the end. It includes `make ci`.")
        lines.append("- No full gate, unless the task names one. The milestone audit runs it.")
    if task.needs_strong_host and is_weak(total_memory()):
        lines.append(
            "- This task needs a strong computer, and this one is weak. Ask before starting."
        )
    return "\n".join(["## Test runs", "", *lines])


def task_brief(project_root: Path, identifier: str, data_dir: Path | None = None) -> str:
    """Render one open task, its scheduling context, and its specification section.

    Raises:
        UnknownTaskError: The plan has no open task with this ID.
    """
    root = project_root.resolve()
    path = root / PLAN_DOC
    if not path.is_file():
        raise UnknownTaskError(f"missing required document: {PLAN_DOC}")
    plan = _Plan(root, read_tasks(path), read_sections(path))
    task = _find_task(plan.tasks, identifier)
    section = plan.section(task)
    serves = _SERVES_FIELD.search(section.text)
    specification = next(iter(link_targets(serves.group())), None) if serves else None
    others = [target for target in link_targets(section.text) if target != specification]
    blocks = [f"# Task brief: `{identifier}`"]
    findings = integrity_findings(root)
    if findings:
        blocks.append(f"WARNING: the plan has {len(findings)} finding(s); run make lint-spec-plan")
    reviews = design_reviews(plan.tasks)
    area = (task.serves or "", task.group)
    if area in reviews:
        blocks.append(f"NOTE: {design_review_line({area: reviews[area]})}")
    blocks += [
        f"## Rules for every task ({PLAN_DOC.as_posix()})\n\n{plan.rules()}",
        f"## Task ({_where(PLAN_DOC, section)})\n\n{section.text}",
        _group_block(plan, task),
        _dependency_block(plan, task),
        _specification_block(root, specification),
        _links_block(root, others),
        _record_block(root, task),
        _test_block(root, task, data_dir),
    ]
    return "\n\n".join(blocks)
