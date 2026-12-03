"""The written agent lane follows dependencies and delivery group audits."""

from pathlib import Path

import pytest

from kn.quality.plan_integrity import integrity_findings
from tests.quality._plan_fixture import (
    human_block,
    plan_with,
    task_block,
    waiting_on,
    write_project,
)


def _requires(block: str, identifier: str) -> str:
    return block.replace(
        "- Dependencies: none.", f"- Requires: `{identifier}`\n- Dependencies: none."
    )


def test_a_later_agent_prerequisite_is_rejected(tmp_path: Path) -> None:
    dependent = _requires(task_block("dependent"), "foundation")
    plan = plan_with(dependent, task_block("foundation"))
    findings = integrity_findings(write_project(tmp_path, plan=plan))
    assert any(
        "dependent" in item and "foundation" in item and "before" in item for item in findings
    )


def test_prerequisite_order_crosses_capability_groups(tmp_path: Path) -> None:
    dependent = _requires(task_block("dependent", capability="foundation"), "model")
    plan = plan_with(task_block("model")).replace(
        "### Feature", f"### Foundation -- `foundation`\n\n{dependent}\n### Feature", 1
    )
    findings = integrity_findings(write_project(tmp_path, plan=plan))
    assert any("dependent" in item and "model" in item and "before" in item for item in findings)


def test_agent_prerequisite_through_a_human_gate_must_also_come_first(tmp_path: Path) -> None:
    dependent = _requires(task_block("dependent"), "approval")
    approval = _requires(human_block("approval"), "prepare")
    plan = plan_with(dependent, approval, task_block("prepare"))
    findings = integrity_findings(write_project(tmp_path, plan=plan))
    assert any("dependent" in item and "prepare" in item and "before" in item for item in findings)


@pytest.mark.parametrize("optional", [False, True])
def test_model_after_delivery_in_the_same_group_is_allowed(tmp_path: Path, optional: bool) -> None:
    delivery = task_block("delivery", optional=optional)
    model = task_block("model", optional=optional).replace(
        "- Dependencies: none.", "- Execution stage: MODEL\n- Dependencies: none."
    )
    findings = integrity_findings(write_project(tmp_path, plan=plan_with(delivery, model)))
    assert findings == []


def test_required_work_after_another_capability_optional_task_is_rejected(tmp_path: Path) -> None:
    optional = task_block("optional", capability="foundation", optional=True)
    plan = plan_with(task_block()).replace(
        "### Feature", f"### Foundation -- `foundation`\n\n{optional}\n### Feature", 1
    )
    findings = integrity_findings(write_project(tmp_path, plan=plan))
    assert any("agent task order" in item and "required" in item for item in findings)


def test_human_prerequisite_cannot_follow_its_agent_dependent(tmp_path: Path) -> None:
    human = human_block("approval")
    dependent = waiting_on(_requires(task_block("dependent"), "approval"), "approval")
    plan = plan_with(dependent, human, audit_human=("approval",))
    findings = integrity_findings(write_project(tmp_path, plan=plan))
    assert any("dependent" in item and "approval" in item and "before" in item for item in findings)


def test_agent_prerequisite_cannot_follow_its_human_dependent(tmp_path: Path) -> None:
    plan = plan_with(_requires(human_block("approval"), "prepare"), task_block("prepare"))
    findings = integrity_findings(write_project(tmp_path, plan=plan))
    assert any("approval" in item and "prepare" in item and "before" in item for item in findings)


def test_interleaved_human_gates_are_explicit_and_may_cross_groups(tmp_path: Path) -> None:
    human = human_block("approval", capability="foundation")
    dependent = waiting_on(_requires(task_block("dependent"), "approval"), "approval")
    plan = plan_with(human, dependent, audit_human=("approval",))
    assert integrity_findings(write_project(tmp_path, plan=plan)) == []


def test_human_prerequisites_include_transitive_gates_and_reject_stale_ids(tmp_path: Path) -> None:
    first = waiting_on(_requires(task_block("collect"), "approval"), "approval")
    second = waiting_on(_requires(task_block("use"), "collect"), "unrelated")
    plan = plan_with(human_block("approval"), first, second, audit_human=("approval",))
    findings = integrity_findings(write_project(tmp_path, plan=plan))
    assert any("`use`" in item and "missing `approval`" in item for item in findings)
    assert any("`use`" in item and "unexpected `unrelated`" in item for item in findings)


def test_invalid_lane_and_human_prerequisite_syntax_are_rejected(tmp_path: Path) -> None:
    invalid = human_block("review").replace("- Lane: HUMAN", "- Lane: OWNER")
    task = task_block().replace(
        "- Dependencies:", "- Human prerequisites: unquoted\n- Dependencies:"
    )
    findings = integrity_findings(write_project(tmp_path, plan=plan_with(invalid, task)))
    assert any("Lane must be AGENT or HUMAN" in item for item in findings)
    assert any("Human prerequisites must list comma-separated" in item for item in findings)
