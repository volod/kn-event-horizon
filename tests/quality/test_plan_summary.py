from pathlib import Path

from kn.quality.plan_summary import main, summary_lines
from tests.quality._plan_fixture import (
    SPEC,
    audit_block,
    human_block,
    plan_with,
    task_block,
    waiting_on,
    write_project,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_repository_plan_is_valid_and_schedulable() -> None:
    lines = summary_lines(PROJECT_ROOT)

    assert lines[0].startswith("tasks: ")
    assert any(line.startswith("priority agent task: ") for line in lines)


def test_summary_counts_statuses_and_selects_required_work(tmp_path: Path) -> None:
    optional = task_block(identifier="optional-first", optional=True)
    required = task_block(identifier="required-next")
    plan = (
        plan_with(required)
        + "\n### Extension -- `extension`\n\n"
        + optional
        + audit_block("extension", ("optional-first",), True)
    )
    root = write_project(tmp_path, plan=plan)

    lines = summary_lines(root)

    assert "tasks: 4" in lines
    assert "statuses: CLEAR=4" in lines
    assert "priority agent task: required-next [feature]" in lines


def test_invalid_plan_summary_refuses_to_schedule(tmp_path: Path) -> None:
    root = write_project(tmp_path, plan=plan_with())

    assert summary_lines(root) == ["plan is invalid; run make lint-spec-plan"]
    assert main(["--root", str(root)]) == 1


def test_required_work_precedes_optional_work_across_capabilities(tmp_path: Path) -> None:
    optional = task_block(identifier="refine-foundation", capability="foundation", optional=True)
    plan = (
        plan_with(task_block())
        + f"\n### Foundation -- `foundation`\n\n{optional}"
        + audit_block("foundation", ("refine-foundation",), True)
    )
    root = write_project(tmp_path, spec=SPEC, plan=plan)

    assert "priority agent task: build-feature [feature]" in summary_lines(root)


def test_priority_skips_task_waiting_on_other_lane(tmp_path: Path) -> None:
    waiting = task_block().replace(
        "- Dependencies: none.", "- Dependencies: none.\n- Requires: `review-feature`"
    )
    next_task = task_block(identifier="prepare-fixtures")
    review = human_block("review-feature")
    waiting = waiting_on(waiting, "review-feature")
    plan = plan_with(review, waiting, next_task, audit_human=("review-feature",))
    root = write_project(tmp_path, plan=plan)

    lines = summary_lines(root)
    assert "agent tasks with human prerequisites: 2" in lines
    assert "priority agent task: prepare-fixtures [feature]" in lines
    assert "priority human task: review-feature [feature]" in lines


def test_priority_reports_lane_blocked_by_open_prerequisite(tmp_path: Path) -> None:
    waiting = task_block().replace(
        "- Dependencies: none.", "- Dependencies: none.\n- Requires: `review-feature`"
    )
    review = human_block("review-feature")
    waiting = waiting_on(waiting, "review-feature")
    plan = plan_with(review, waiting, audit_human=("review-feature",))
    root = write_project(tmp_path, plan=plan)

    assert "priority agent task: all waiting on prerequisites" in summary_lines(root)
