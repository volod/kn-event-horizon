# Waiting lane in the plan status

## Work contract

Direct request of the project owner: after the latest plan order, `make plan-status` prints no
prompt for the next human task. Investigate and fix it.

## Implementation and decisions

- The selection was correct. Each of the 24 human tasks has an open `Requires` entry, so none is ready.
  This state came with the [MVP order](0226-adhoc-microelectronics-mvp-priority.md), which put the
  account tasks behind the MVP. The later changes for the data lake and the topics did not cause it.
- The fault was the report. `all waiting on prerequisites` named no task and no reason, and the prompt
  section was missing without a word, so a correct result looked like a defect.
- When all tasks of a lane wait, `make plan-status` now names the first one in plan order, the
  number of open tasks before it and the first of them. The prompt section says that there is no
  prompt yet. `make plan-prompt` gives the same reason in its error and still exits with an error.
- The prompt of a waiting task stays out. It would ask the owner to decide on sources before the
  dossiers and the decision sheet exist. The prompt texts and the plan order did not change.

## Discovered work

None.

## Acceptance evidence

Status: accepted.

- Before: `priority human task: all waiting on prerequisites` and no human prompt section. After: the
  line names `authorize-microelectronics-sources`, which waits for 2 open tasks, first
  `microelectronics-source-terms-review`, and the prompt section repeats the reason.
- A throwaway script removed or added `Requires` entries in memory. A ready human task gets its
  prompt as before, a lane without tasks shows `none`, and a waiting agent lane names the human task
  that it waits for.
- No test was added: this is repository tooling, which
  [needs none](../../guide/development.md#what-deserves-a-test).
- `make ci-task` and `git diff --check` pass.

## Task review

Not required: a direct request.

## Handoff

Tasks before and after: 219. No capability changes its status.
