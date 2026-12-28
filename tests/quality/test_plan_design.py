from pathlib import Path

import pytest

from kn.quality.plan_brief import task_brief
from kn.quality.plan_design import DESIGN_REVIEW_TASKS
from kn.quality.plan_summary import summary_lines
from tests.quality._plan_fixture import (
    audit_block,
    plan_with,
    task_block,
    write_project,
)

FOUND = "- Discovered in: [Record 0001](records/0001-example.md), D-1\n- Dependencies:"
REVIEW = "design review before the next task: `feature` in `feature` ({})"


def _project(root: Path, found: int, planned: int = 0) -> Path:
    names = tuple(f"fix-{number}" for number in range(found))
    others = tuple(f"build-{number}" for number in range(planned))
    blocks = [task_block(name).replace("- Dependencies:", FOUND) for name in names]
    blocks += [task_block(name) for name in others]
    return write_project(root, plan=plan_with(*blocks))


def test_many_open_findings_in_one_capability_ask_for_a_design_review(tmp_path: Path) -> None:
    root = _project(tmp_path, DESIGN_REVIEW_TASKS)

    lines = summary_lines(root)

    assert f"tasks from discovered work: {DESIGN_REVIEW_TASKS}" in lines
    assert any(line.startswith(REVIEW.format(DESIGN_REVIEW_TASKS)) for line in lines)
    assert f"NOTE: {REVIEW.format(DESIGN_REVIEW_TASKS)}" in task_brief(root, "fix-0")


@pytest.mark.parametrize(("found", "planned"), [(DESIGN_REVIEW_TASKS - 1, 1), (0, 6)])
def test_few_findings_and_planned_work_ask_for_no_review(
    tmp_path: Path, found: int, planned: int
) -> None:
    root = _project(tmp_path, found, planned)

    lines = summary_lines(root)

    assert f"tasks from discovered work: {found}" in lines
    assert not any(line.startswith("design review") for line in lines)
    assert "NOTE: design review" not in task_brief(root, "build-0")


def test_findings_of_one_capability_in_other_groups_are_counted_apart(tmp_path: Path) -> None:
    first, second = [
        [task_block(f"{group}-{n}").replace("- Dependencies:", FOUND) for n in range(2)]
        for group in ("fix", "tune")
    ]
    other = "\n### Speed -- `speed`\n\n" + "\n".join(second)
    other += "\n" + audit_block("speed", ("tune-0", "tune-1"))
    root = write_project(tmp_path, plan=plan_with(*first) + other)

    lines = summary_lines(root)

    assert "tasks from discovered work: 4" in lines
    assert not any(line.startswith("design review") for line in lines)
