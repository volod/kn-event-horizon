from pathlib import Path

import pytest

from kn.quality.plan_model import read_registry, read_tasks
from tests.quality._plan_fixture import SPEC, plan_with, task_block, write_project


def test_registry_and_task_metadata_are_parsed(tmp_path: Path) -> None:
    root = write_project(tmp_path)

    registry = read_registry(root / "docs/design/spec.md")
    tasks = read_tasks(root / "docs/impl/plan.md")

    assert [capability.identifier for capability in registry] == ["foundation", "feature"]
    assert registry[0].status == "shipped"
    assert [(task.identifier, task.serves, task.agent_status) for task in tasks] == [
        ("build-feature", "feature", "CLEAR"),
        ("feature-implementation-audit", "feature", "CLEAR"),
    ]


def test_fenced_task_examples_are_not_parsed(tmp_path: Path) -> None:
    plan = plan_with(task_block()) + "\n```markdown\n#### example-task\n```\n"
    root = write_project(tmp_path, plan=plan)

    assert [task.identifier for task in read_tasks(root / "docs/impl/plan.md")] == [
        "build-feature",
        "feature-implementation-audit",
    ]


def test_only_the_capability_registry_table_is_parsed(tmp_path: Path) -> None:
    spec = (
        SPEC
        + """

## Another table

| # | Capability | Status | How it is evaluated | Implementation |
| --- | --- | --- | --- | --- |
| 3 | `ignored` | planned | Other | - |
"""
    )
    root = write_project(tmp_path, spec=spec)

    assert [item.identifier for item in read_registry(root / "docs/design/spec.md")] == [
        "foundation",
        "feature",
    ]


def test_wrapped_prerequisites_are_preserved(tmp_path: Path) -> None:
    block = task_block() + "\n- Requires: `first-task`,\n  `second-task`\n"
    root = write_project(tmp_path, plan=plan_with(block))
    task, _ = read_tasks(root / "docs/impl/plan.md")
    assert task.fields["requires"] == "`first-task`, `second-task`"


@pytest.mark.parametrize(
    "fence",
    [
        pytest.param("~~~markdown\n#### example-task\n~~~", id="tildes"),
        pytest.param("````markdown\n```\n#### example-task\n```\n````", id="nested"),
    ],
)
def test_every_kind_of_fence_hides_its_tasks(tmp_path: Path, fence: str) -> None:
    root = write_project(tmp_path, plan=plan_with(f"{fence}\n\n{task_block()}"))

    assert [task.identifier for task in read_tasks(root / "docs/impl/plan.md")] == [
        "build-feature",
        "feature-implementation-audit",
    ]


def test_a_fence_ends_a_wrapped_field(tmp_path: Path) -> None:
    fence = "  ~~~text\n  `third-task`\n  ~~~\n"
    block = f"{task_block()}\n- Requires: `first-task`,\n  `second-task`\n{fence}"
    root = write_project(tmp_path, plan=plan_with(block))

    task, _ = read_tasks(root / "docs/impl/plan.md")

    assert task.fields["requires"] == "`first-task`, `second-task`"


def test_fenced_registry_rows_and_headings_are_not_parsed(tmp_path: Path) -> None:
    fence = "\n\n~~~text\n| 3 | `example` | planned | Other | - |\n## Example\n~~~\n\n"
    spec = SPEC.rstrip("\n") + fence + "| 4 | `later` | planned | Other | - |\n"
    root = write_project(tmp_path, spec=spec)

    assert [item.identifier for item in read_registry(root / "docs/design/spec.md")] == [
        "foundation",
        "feature",
        "later",
    ]
