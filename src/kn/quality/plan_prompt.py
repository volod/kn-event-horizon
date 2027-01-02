"""Render short session prompts that send an agent to one plan task.

A prompt names only the task ID and its lane. The agent reads the task itself with
`make plan-task`, so hand-edited tasks never break a template. A new lane or task kind
adds one template.
"""

from kn.quality.plan_model import AGENT_LANE, HUMAN_LANE

FINDING_RULE = (
    "Keep the planned work to the scope boundary of the task. "
    "Do not search for rare cases, the milestone audit does. "
    "Fix a bug that you meet in this task and rerun only the related tests. Plan it, with evidence and "
    "an acceptance check, when the fix is large or changes the design. Collect related findings by root "
    "cause in one bugfix task of at most medium size. Remove or refuse behavior that nothing uses. "
    "Leave no finding only documented or for a person to remember. "
    "When a decision is mine to make, ask me at once with the options, your recommendation and the "
    "option to create a human task. Report each fix or linked task ID."
)

CHECK_RULE = (
    "Test the main path and the promised result, then finish with one `make ci-task`. Do not run the full "
    "gates, unless the task names one or is a milestone audit. A task that changes keys, identity, "
    "deletion or the raw archive also tests recovery and a repeated load."
)

REBUILD_LOCAL_DATABASE = "Rebuild the local development database if needed."

AGENT_PROMPT = (
    "Implement plan task `{task}`. Run `make plan-task TASK={task}` and treat its output as the "
    'contract. Follow AGENTS.md "Start work" and "Finish work". '
    "Stop and report if a dependency is unmet. "
    f"{CHECK_RULE} "
    "Only a milestone audit starts an independent review. It first decides what stays. "
    f"{FINDING_RULE} "
    "Report gate results, skipped gates, the review verdict of an audit and task counts before "
    "and after. "
    f"{REBUILD_LOCAL_DATABASE} "
    "Do not commit."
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
