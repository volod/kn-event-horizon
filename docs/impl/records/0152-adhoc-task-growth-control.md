# Task growth control

## Work contract

Direct request of the project owner: find out why the plan keeps growing although tasks are finished,
then make the necessary updates to the rules, the session prompt and the plan.

## Findings

Measured from the revisions of `docs/impl/plan.md`, up to and including record 0151.

| Measure | Before task reviews and the rule for discovered work | Since the rule (`090f003`) |
| --- | --- | --- |
| Closed plan tasks | 94 | 19 |
| Tasks added by the same changes | 21 | 25 |
| New tasks for each closed task | 0.2 | 1.3 |

- 14 of the 19 closed tasks were themselves discovered work, and they produced 18 of the 25 new tasks.
  The rate does not fall from one generation to the next. The sample covers two days.
- Eight discovered tasks stood before `compact-key-contract`, the main work of the group. All 12 open
  ones were prerequisites of the group audit, for which 70 of the 171 tasks wait.
- By their records, about 13 of the 26 discovered tasks, with one from record 0141, are defects on a
  path in use, 7 are extreme values or future costs, and 6 are project tooling.
- Causes: the session prompt told the agent to turn findings into tasks, the workflow named no threshold,
  and new tasks joined the current group, often first.

## Implementation and decisions

- The [task threshold](../../guide/planning-workflow.md#task-threshold) states when a note becomes a
  task, and [where the task goes](../../guide/planning-workflow.md#place-a-new-task). `AGENTS.md`, the
  record template and the agent prompt in `src/kn/quality/plan_prompt.py` refer to it.
- Notes of a discovered tooling task become tasks only after the owner approves them.
- The plan check still requires every member of a group in its audit, so the choice of the group decides
  what waits.
- The project template has the same threshold, prompt and record template. Its groups belong to one
  capability each, so it places a new task by the capability whose promise the defect breaks.
- At the owner's request the template also has the checks of records 0149, 0150 and 0151: the records
  index, reference links and code fences.
- The plan command imports `markdown-it-py` since record 0150, which only the `dev` extra installed,
  so `kn-plan` failed in a plain install. It is now a runtime dependency here and in the template,
  and `tests/test_installed_commands.py` guards every installed command.

| Open discovered task | Decision |
| --- | --- |
| `open-comment-check` | Dropped: no current document has a comment block |
| `source-readme-checks` | Dropped: no link in those pages is broken |
| `unused-serial-test-lock` | Dropped: the unused lock causes no failure |
| `row-timestamp-precision` | Dropped and listed as a [known limitation](../current/data-contracts.md#observed-package-and-limitations): no package dataset has a timestamp column |
| `batch-reference-check-cost`, `lifecycle-replay-scale` | Moved to `operations-hardening`, before its performance gate |
| `rebuild-reader-deadlock`, `utc-database-sessions` | Kept in `compact-keys`, now after `compact-key-adoption` |
| `substitute-relation-grouping`, `emptied-observation-conditions`, `interchange-import-validity`, `price-break-without-price` | Kept in place, after `compact-key-adoption` |

The owner keeps `utc-database-sessions` although its observed failures are at the ends of the calendar,
because correct time zone handling is essential. The threshold is no reason to drop it later.

The six kept tasks still precede the group audit, because the groups of their capabilities are
closed and core work comes before the domain pipelines.

Check the effect after the next 10 closed tasks: new tasks for each closed task should be well
below 1. `make plan-diff BASE=<revision>` lists both.

## Discovered work

None.

## Acceptance evidence

Status: accepted.

- `test_agent_prompt_carries_discovered_work_and_review_rules` failed with the former prompt and passes.
- `make lint-md`, `make lint-spec-plan` and `make ci-task` pass.

## Task review

Not required: a direct request outside the plan.

## Handoff

Before: 171 tasks, 149 agent, 22 human; CLEAR=134. After: 167 tasks, 145 agent, 22 human; CLEAR=130.
The other statuses did not change. Priority agent task: `compact-key-contract`.
