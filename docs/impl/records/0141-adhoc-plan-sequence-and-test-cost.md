# Plan sequence and test cost

## Work contract

Direct request of the project owner: analyse the forward plan and rearrange tasks or groups into an
optimised development sequence that takes the [test run rules](0140-adhoc-test-run-time.md) into
account, and update the project template where needed.

## Findings and decisions

The sequence was simulated by taking the task that `make plan-status` offers, with the rules for the
full suite, over the 124 required agent tasks.

| Finding | Change |
| --- | --- |
| `internal-surrogate-evaluation` needs a strong computer and was a prerequisite of the audit of the first group. Six required tasks could not finish on a weak computer, among them that audit. | The study moves to `model-baseline`, whose baseline uses its decision. The audit of the first group keeps the key roles; the model baseline audit takes over the checks of surrogates and partitions. |
| `identity-write-scale-variance` makes a full run fail without a defect, and it was the fifth task. | It opens the plan, after the rebuild deadlock found during this work (D-1), which has the same effect. |
| Six tasks for the general engine and matching need no owner input, but stood in a group of 27 tasks, most of them behind approvals and near the end. An engine change repeats every source suite that exists. | They form the group `source-acquisition` with an audit, directly after the space sources. The crawlers require that audit. |
| `Requires` chained sources that do not use each other's result. A missing curator held up space weather and visibility geometry, and a missing DigiKey account held up all other crawlers. | Sources require their approval, their contracts and what they use. Inside the space, microelectronics and distributed edge groups the tasks that need a curator follow those that do not. |
| New domain contracts could start before the key roles that the contract compiler will demand. | Every task that creates contracts requires `compact-keys-implementation-audit`. |
| A full run was due directly before an audit that runs it again, or in an audit directly after a task whose gate had run it. | A recorded pass names the content it tested and holds until a file outside the documentation changes. `vocabulary-namespace` follows `domain-seeds`, so one pass can cover both audits. |

Kept on purpose:

- The domain contracts stay in the groups of their sources. One group for all of them would save one
  audit, but part the contracts from the first data that tests them, and every later rebuild would
  carry their tables.
- The dashboard groups stay separate. Each domain has planted cases of its own, and one refused
  approval would hold up the acceptance of the others.
- No acceptance gate is removed. The two moved checks are named above.

## Discovered work

| Note and evidence | Outcome |
| --- | --- |
| D-1: A rebuild can deadlock with autovacuum. It failed `make ci-local` in `test_cli_merge_split_rebuild_and_reclassify`: `DROP TABLE system.source_catalogue` and `autovacuum: ANALYZE system.source_catalogue` waited for each other. A two-table reproduction confirms the order of locks as the cause. The drop is older than this change. | [`rebuild-autovacuum-deadlock`](0142-data-contracts-rebuild-autovacuum-deadlock.md), the first task of the plan |

## Acceptance evidence

Status: accepted.

- Result of the simulation:

| Measure | Before | After |
| --- | --- | --- |
| Full runs for all required tasks | 41 | 33, and 4 more only where an audit changes code |
| Required agent tasks that can finish without a strong computer | 118 of 124 | 120 of 125 |
| Agent tasks that wait when the DigiKey account is missing | 9 | 2 |
| Agent tasks that wait when the space curator is missing | 41 | 39 |

- All 8 full runs come from the rule that a pass covers its content: the earlier order also needs 33
  with it. The new order adds one audit and needs no more runs. Its gain is in the work that no
  longer waits.
- Without a strong computer the study, the model baseline with its audit and the two release tasks remain.
- All 163 task IDs remain and `source-acquisition-implementation-audit` and
  `rebuild-autovacuum-deadlock` are new: 165 tasks, 143 agent and 22 human. The simulation does not
  include the latter.
- `make lint-spec-plan` reports no finding, also after each step of a dry run that removes the finished
  tasks in order.
- `tests/quality/test_full_suite.py` covers a pass that holds for its content, a changed file, a file
  that changes during the run, and the limit of five tasks.
- The project template has the same rule for a covered pass and the same
  [rules for sequence and test cost](../../guide/planning-workflow.md#sequence-and-test-cost).

## Task review

Not required: a direct request outside the plan.

## Handoff

The next agent task is `rebuild-autovacuum-deadlock`, then `identity-write-scale-variance`. The
first human task, `provide-supply-source-access`, is ready.
