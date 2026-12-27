"""Render short session prompts that send an agent to one plan task.

A prompt names only the task ID and its lane. The agent reads the task itself with
`make plan-task`, so hand-edited tasks never break a template. A new lane or task kind
adds one template.
"""

from kn.quality.plan_model import AGENT_LANE, HUMAN_LANE

AGENT_PROMPT = (
    "Implement plan task `{task}`. Run `make plan-task TASK={task}` and treat its output as the "
    'contract. Follow AGENTS.md "Start work" and "Finish work". '
    "Start an independent review only when the task is a group audit. Record findings outside the "
    "task scope as Discovered work in the task record. Add a plan task only for a finding that "
    "meets the task threshold in docs/guide/planning-workflow.md, and drop the others with a "
    "reason. Stop and report if a dependency is unmet. Report gate results, skipped gates, the "
    "review verdict of an audit, task counts before and after, and each new task with the "
    "threshold condition it meets. Do not commit."
)

HUMAN_PROMPT = (
    "Help me complete human task `{task}`. Run `make plan-task TASK={task}`, prepare everything "
    "an agent can (drafts, commands, checklists), and ask me for each decision or input the task "
    "needs. Take no external or irreversible action until I confirm it. Record my decision and "
    "the evidence in the task record, then update the plan."
)

PROMPT_TEMPLATES = {AGENT_LANE: AGENT_PROMPT, HUMAN_LANE: HUMAN_PROMPT}


def task_prompt(identifier: str, lane: str) -> str:
    """Return the session prompt for one task as a single line that copies whole."""
    return PROMPT_TEMPLATES[lane].format(task=identifier)
