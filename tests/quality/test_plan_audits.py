"""Group closure and consumer handoffs are enforced as tasks leave the plan."""

from pathlib import Path

from kn.quality.plan_integrity import integrity_findings
from tests.quality._plan_fixture import (
    audit_block,
    human_block,
    plan_with,
    task_block,
    waiting_on,
    write_project,
)


def test_group_without_closing_audit_is_rejected(tmp_path: Path) -> None:
    plan = plan_with(task_block()).replace(audit_block("feature", ("build-feature",)), "")
    assert any("end the group" in f for f in integrity_findings(write_project(tmp_path, plan=plan)))


def test_audit_must_wait_for_the_measured_run(tmp_path: Path) -> None:
    plan = plan_with(task_block("run", status="RUN NEEDED")).replace("- Requires: `run`\n", "")
    findings = integrity_findings(write_project(tmp_path, plan=plan))
    assert any("audit must require run" in finding for finding in findings)


def test_cross_lane_consumer_needs_reviewed_producer(tmp_path: Path) -> None:
    producer = plan_with(task_block("produce"))
    approval = human_block("approve") + "\n- Requires: `produce`\n"
    consumer = waiting_on(task_block("consume") + "\n- Requires: `approve`\n", "approve")
    audit = waiting_on(audit_block("use", ("consume",)), "approve")
    plan = f"{producer}\n### Use -- `use`\n\n{approval}\n{consumer}\n{audit}"
    root = write_project(tmp_path, plan=plan)
    assert any("require producer audit" in f for f in integrity_findings(root))
    path = root / "docs/impl/plan.md"
    path.write_text(
        plan.replace("Requires: `approve`", "Requires: `approve`, `feature-implementation-audit`")
    )
    assert integrity_findings(root) == []


def test_last_open_audit_can_run_after_members_leave(tmp_path: Path) -> None:
    plan = (
        plan_with(task_block())
        .replace(task_block(), "")
        .replace("- Requires: `build-feature`\n", "")
    )
    assert integrity_findings(write_project(tmp_path, plan=plan)) == []
