from pathlib import Path

SPEC = """# Design

## Capability Registry

| # | Capability | Status | How it is evaluated | Implementation |
| --- | --- | --- | --- | --- |
| 1 | `foundation` | shipped | Fresh setup passes | [Foundation](../impl/current.md) |
| 2 | `feature` | planned | Fixture behavior passes | - |
"""


def task_block(
    identifier: str = "build-feature",
    *,
    capability: str = "feature",
    status: str = "CLEAR",
    optional: bool = False,
) -> str:
    suffix = " (optional)" if optional else ""
    return f"""#### {identifier}{suffix}

Describe future product behavior.

- Serves: `{capability}` -- [Feature](../design/spec.md#feature)
- Agent status: {status}
- Dependencies: none.
- User-visible outcome: A user can exercise the feature.
- Scope boundary: The fixture path only; deployment is outside scope.
- Data and artifact paths: `tests/fixtures/` only.
- Execution path: Add a module and deterministic tests.
- Acceptance gates: `make ci` passes or the negative result is recorded.
- Documentation target: [Current state](current.md).
"""


def human_block(
    identifier: str, *, capability: str = "feature", status: str = "HUMAN-GATED"
) -> str:
    return task_block(identifier, capability=capability, status=status).replace(
        "- Agent status:", "- Lane: HUMAN\n- Agent status:"
    )


def waiting_on(block: str, *identifiers: str) -> str:
    ids = ", ".join(f"`{identifier}`" for identifier in identifiers)
    return block.replace("- Dependencies:", f"- Human prerequisites: {ids}\n- Dependencies:")


def audit_block(group: str, members: tuple[str, ...], optional: bool = False) -> str:
    block = task_block(f"{group}-implementation-audit", optional=optional)
    if members:
        ids = ", ".join(f"`{identifier}`" for identifier in members)
        block = block.replace("- Dependencies:", f"- Requires: {ids}\n- Dependencies:")
    return block


def plan_with(*blocks: str, audit_human: tuple[str, ...] = ()) -> str:
    content = "\n".join(blocks) if blocks else "No open tasks."
    agent = [block for block in blocks if "- Lane: HUMAN\n" not in block]
    if agent:
        ids = tuple(block.split()[1] for block in agent)
        audit = audit_block("feature", ids, "(optional)" in agent[0].splitlines()[0])
        content += "\n" + (waiting_on(audit, *audit_human) if audit_human else audit)
    return f"""# Plan

## Implementation Tasks

### Feature -- `feature`

{content}"""


def write_project(root: Path, *, spec: str = SPEC, plan: str | None = None) -> Path:
    (root / "docs/design").mkdir(parents=True)
    (root / "docs/impl").mkdir(parents=True)
    (root / "docs/design/spec.md").write_text(spec, encoding="utf-8")
    resolved_plan = plan if plan is not None else plan_with(task_block())
    (root / "docs/impl/plan.md").write_text(resolved_plan, encoding="utf-8")
    return root
