"""Render short session prompts that send an agent to one plan task.

A prompt names only the task ID and its lane. The agent reads the task itself with
`make plan-task`, so hand-edited tasks never break a template. A new lane or task kind
adds one template.
"""

from kn.quality.plan_model import AGENT_LANE, HUMAN_LANE

FINDING_RULE = (
    "Record every bug, issue or corner case under Discovered work with evidence as you find it. "
    "Before closing, fix it in scope and verify the fix, or create or update a plan task with "
    "an acceptance check. Report each fix or linked task ID."
)

AGENT_PROMPT = (
    "Implement plan task `{task}`. Run `make plan-task TASK={task}` and treat its output as the "
    'contract. Follow AGENTS.md "Start work" and "Finish work". '
    "Stop and report if a dependency is unmet. "
    "Start an independent review only when the task is a group audit. "
    f"{FINDING_RULE} "
    "Report gate results, skipped gates, the review verdict of an audit and task counts before "
    "and after. Do not commit."
)

HUMAN_PROMPT = (
    "Help me complete human task `{task}`. Run `make plan-task TASK={task}`, prepare everything "
    "an agent can (drafts, commands, checklists), and ask me for each decision or input the task "
    "needs. Take no external or irreversible action until I confirm it. Record my decision and "
    "the evidence in the task record, then update the plan. "
    f"{FINDING_RULE}"
)

PROMPT_TEMPLATES = {AGENT_LANE: AGENT_PROMPT, HUMAN_LANE: HUMAN_PROMPT}


def task_prompt(identifier: str, lane: str) -> str:
    """Return the session prompt for one task as a single line that copies whole."""
    return PROMPT_TEMPLATES[lane].format(task=identifier)
