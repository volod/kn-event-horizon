# Request check rule for agents

## Work contract

Direct request of the project owner: add an agent rule that every prompt, and an ad hoc one most of
all, is checked for integrity and completeness. The agent has to think critically and not agree
without an investigation. It has to make sure that the person understands the problem and the
consequences of a directive. It must not raise needless alerts, because a person who gets too many
ignores all of them. The same rule goes into the `agent-roll` repository. The owner gave an example
rule to improve.

## Implementation and decisions

- Reason and evidence: in the work of [record 0226](0226-adhoc-microelectronics-mvp-priority.md) the
  owner said that agents do not see a section of the plan. The agent agreed first and checked
  afterwards. The section was in the wrong document, but the cause was the opposite: every task
  brief printed it.
- The rule is a section of [AGENTS.md](../../../AGENTS.md) and not a skill. A skill loads only when something
  triggers it, and this check applies to every prompt.
- The example asked for a confirmation before every change, also when the task is clear. That is the
  alert that people learn to ignore. The rule has three levels instead: act, tell and ask. A
  question needs an expensive wrong guess and an open result or an unseen consequence.
- The example only checked for ambiguity. The rule also checks the claims of the prompt, its
  conflicts with the goal and earlier decisions, and its consequences.
- To show understanding, the agent describes what each choice changes for the person. It does not
  ask for a plain yes and does not test knowledge.
- The form of a question stays in
  [Ask for a decision](../../guide/planning-workflow.md#ask-for-a-decision). The rule links it.
- The text describes any person, because the rule is shared. It has no personal details of the owner.

## Discovered work

None.

## Acceptance evidence

Status: accepted.

- The levels were applied on paper to the last three requests of the owner. None reaches the level
  Ask. The microelectronics priority and the move of the plan section reach Tell: the first for the
  archived data that cannot be imported again, the second for the corrected cause. This request
  reaches Tell for the changes to the example.
- `make ci-task` passes. No code changed, so no test ran. In `agent-roll`, `make ci` passes.
- No test can prove that an agent follows the rule. Check the effect on later sessions: questions
  that nearly always end with the recommended answer mean that the threshold is too low. Work that
  the owner has to send back because of a misread request means that it is too high.

## Task review

Not required, this is no group audit.

## Handoff

- No plan task was added, removed or accepted.
