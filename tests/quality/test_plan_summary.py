from pathlib import Path

from kn.quality.host import GIB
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


def test_a_weak_computer_gets_the_tasks_for_a_strong_one_last(tmp_path: Path) -> None:
    strong = task_block(identifier="large-backfill").replace(
        "- Agent status:", "- Host: STRONG\n- Agent status:"
    )
    root = write_project(tmp_path, plan=plan_with(strong, task_block(identifier="small-task")))

    weak = summary_lines(root, 15 * GIB)
    assert "computer: weak, 15.0 GiB; tasks that need a strong one: 1" in weak
    assert "priority agent task: small-task [feature]" in weak

    for memory in (64 * GIB, None):
        assert "priority agent task: large-backfill [feature]" in summary_lines(root, memory)


def test_a_weak_computer_is_told_when_only_a_task_for_a_strong_one_is_ready(
    tmp_path: Path,
) -> None:
    strong = task_block().replace("- Agent status:", "- Host: STRONG\n- Agent status:")
    root = write_project(tmp_path, plan=plan_with(strong))

    expected = "priority agent task: build-feature (needs a strong computer) [feature]"
    assert expected in summary_lines(root, 15 * GIB)


def test_the_summary_tells_the_state_of_the_full_suite(tmp_path: Path) -> None:
    lines = summary_lines(write_project(tmp_path))

    assert any(line.startswith("full suite: 0 of 5 tasks finished") for line in lines)
