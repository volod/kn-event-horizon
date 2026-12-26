from pathlib import Path

import pytest

from kn.quality.plan_integrity import integrity_findings, main
from tests.quality._plan_fixture import SPEC, human_block, plan_with, task_block, write_project

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_repository_specification_and_plan_agree() -> None:
    assert integrity_findings(PROJECT_ROOT) == []


def test_a_healthy_planned_capability_and_task_agree(tmp_path: Path) -> None:
    assert integrity_findings(write_project(tmp_path)) == []


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("- Serves: `feature`", "- Serves: `unknown`", "unregistered capability"),
        ("- Agent status: CLEAR", "- Agent status:", "Agent Status"),
        ("- Acceptance gates:", "- Other gates:", "Acceptance Gates"),
    ],
)
def test_invalid_task_metadata_is_named(
    tmp_path: Path,
    old: str,
    new: str,
    expected: str,
) -> None:
    plan = plan_with(task_block()).replace(old, new)

    findings = integrity_findings(write_project(tmp_path, plan=plan))

    assert any(expected in finding for finding in findings)


def test_human_status_in_the_agent_lane_is_rejected(tmp_path: Path) -> None:
    plan = plan_with(task_block(status="HUMAN-GATED"))

    findings = integrity_findings(write_project(tmp_path, plan=plan))

    assert any("invalid in the AGENT lane" in finding for finding in findings)


def test_clear_status_in_the_human_lane_is_rejected(tmp_path: Path) -> None:
    plan = plan_with(human_block("review-feature", status="CLEAR"))

    findings = integrity_findings(write_project(tmp_path, plan=plan))

    assert any("invalid in the HUMAN lane" in finding for finding in findings)


def test_required_work_cannot_follow_optional_work(tmp_path: Path) -> None:
    optional = task_block(identifier="nice-to-have", optional=True)
    required = task_block(identifier="required-work")
    plan = plan_with(optional, required)

    findings = integrity_findings(write_project(tmp_path, plan=plan))

    assert any("follows optional work" in finding for finding in findings)


def test_planned_capability_requires_a_task(tmp_path: Path) -> None:
    plan = plan_with()

    findings = integrity_findings(write_project(tmp_path, plan=plan))

    assert any("planned but no forward task" in finding for finding in findings)


def test_shipped_capability_requires_a_current_link(tmp_path: Path) -> None:
    spec = SPEC.replace("[Foundation](../impl/current.md)", "none")

    findings = integrity_findings(write_project(tmp_path, spec=spec))

    assert any("no current-documentation link" in finding for finding in findings)


def test_forward_plan_rejects_history_and_dates(tmp_path: Path) -> None:
    plan = plan_with(task_block()).replace(
        "Describe future product behavior.",
        "DONE on 2026-01-01.",
    )

    findings = integrity_findings(write_project(tmp_path, plan=plan))

    assert any("history or a date" in finding for finding in findings)


def test_malformed_task_heading_is_reported(tmp_path: Path) -> None:
    plan = plan_with(task_block()).replace("#### build-feature", "#### Build feature")

    findings = integrity_findings(write_project(tmp_path, plan=plan))

    assert any("malformed task heading" in finding for finding in findings)


def test_missing_documents_are_reported(tmp_path: Path) -> None:
    assert integrity_findings(tmp_path) == [
        "missing required document: docs/design/spec.md",
        "missing required document: docs/impl/plan.md",
    ]


def test_main_returns_failure_for_invalid_documents(tmp_path: Path) -> None:
    write_project(tmp_path, plan=plan_with())

    assert main(["--root", str(tmp_path)]) == 1


def test_agent_delivery_group_cannot_recur(tmp_path: Path) -> None:
    foundation = task_block(identifier="build-foundation", capability="foundation")
    repeat = task_block(identifier="more-foundation", capability="foundation")
    plan = (
        plan_with(task_block()).replace(
            "### Feature", f"### Foundation -- `foundation`\n\n{foundation}\n### Feature", 1
        )
        + f"\n### Foundation -- `foundation`\n\n{repeat}"
    )

    findings = integrity_findings(write_project(tmp_path, plan=plan))

    assert any("contiguous" in finding for finding in findings)


@pytest.mark.parametrize(
    ("requires", "expected"),
    [
        ("`missing`", "requires unknown open task"),
        ("build-feature", "comma-separated backticked task IDs"),
        ("`build-feature`", "task dependency cycle"),
        ("`optional-work`", "required work depends on optional task"),
    ],
)
def test_invalid_task_prerequisites_are_reported(
    tmp_path: Path, requires: str, expected: str
) -> None:
    required = task_block().replace(
        "- Dependencies: none.", f"- Dependencies: none.\n- Requires: {requires}"
    )
    optional = task_block(identifier="optional-work", optional=True)
    root = write_project(tmp_path, plan=plan_with(required, optional))

    assert any(expected in finding for finding in integrity_findings(root))


def test_a_task_can_only_ask_for_a_strong_computer(tmp_path: Path) -> None:
    block = task_block().replace("- Agent status:", "- Host: {}\n- Agent status:")
    healthy = write_project(tmp_path / "strong", plan=plan_with(block.replace("{}", "STRONG")))
    assert integrity_findings(healthy) == []
    unknown = write_project(tmp_path / "unknown", plan=plan_with(block.replace("{}", "weak")))
    assert any("Host can only be STRONG" in finding for finding in integrity_findings(unknown))


@pytest.mark.parametrize("mark", ["```", "~~~"])
def test_fenced_plan_text_is_not_checked(tmp_path: Path, mark: str) -> None:
    fence = f"{mark}text\n#### Build feature\nDONE on 2026-01-01.\n{mark}\n\n"
    plan = plan_with(task_block()).replace("- Serves:", f"{fence}- Serves:", 1)

    assert integrity_findings(write_project(tmp_path, plan=plan)) == []


def test_an_open_comment_does_not_hide_the_plan_after_it(tmp_path: Path) -> None:
    plan = f"{plan_with(task_block())}\n<!-- open note\n\n#### Bad heading\n\nDONE\n"

    findings = integrity_findings(write_project(tmp_path, plan=plan))

    assert any("malformed task heading" in finding for finding in findings)
    assert any("history or a date" in finding for finding in findings)


def test_the_sequence_heading_does_not_count_in_a_fence(tmp_path: Path) -> None:
    heading = "## Implementation Tasks"
    plan = plan_with(task_block()).replace(heading, f"~~~text\n{heading}\n~~~")

    findings = integrity_findings(write_project(tmp_path, plan=plan))

    assert "docs/impl/plan.md: missing required section 'Implementation Tasks'" in findings
