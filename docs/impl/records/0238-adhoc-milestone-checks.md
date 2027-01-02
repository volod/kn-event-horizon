# Milestone checks

## Work contract

Direct request of the project owner on 2027-01-02, in three messages. The full request was to stop
proving after every task that an unfinished state is correct, because later tasks can change the design,
to keep fixing a bug in the task that finds it, and still to audit at milestones, so that a wrong direction
does not show only at the end. After two proposals the owner decided:

> yes, please update the agent rules, task prompt, task gate and plan to this process, including the
> early trial load into a disposable database

## Findings

Measured from the run evidence and the session logs of the development computer since 2026-12-30.

| Finding | Evidence |
| --- | --- |
| Checks take most of a task | 14 ordinary tasks: 1.2 h of work on average, of which 0.8 h were checks. About half of that was the full gate |
| The full database run seldom finds a defect | 78 of its 82 recorded runs passed. They took 12.8 h |
| Audits do find defects | Records 0222, 0224 and 0233 list major findings that every gate had passed |
| Later work changes a part of earlier work, not most of it | About 80% of the lines added to `src/` in November and early December still exist |
| The first run from real data to an answer was far away | `microelectronics-mvp-run` was agent task 49 of 192 |

## Implementation and decisions

- **Rules.** [Task and milestone checks](../../guide/planning-workflow.md#task-and-milestone-checks)
  has the process. `AGENTS.md`, the session prompt, `make plan-task`, the guides, the record
  template and the specification follow it.
- **Bugs stay in their task.** The first proposal moved them to one bugfix task for each milestone.
  The owner objected, because a later task has to build the context again. Only a large fix or a
  change of the design is planned.
- **Exception.** Keys, identity, deletion and the raw archive keep their recovery checks in every task.
- **Direction check.** An audit first runs the whole path and decides what to keep, change or drop. The
  full gates and the review follow for what stays.
- **Task gate.** `make ci-task` is now `make ci` and the named database cases of the changed paths.
  A shared change no longer runs every named case, and changed heavy tests and the InvenTree stack
  wait for the milestone. The gate prints what it leaves out.
- **Plan.** 34 required groups became 16 milestones, and `first-path` is new. The 8 optional groups
  stay as they are, because the owner chooses each one separately. Each merged audit keeps the
  focus, the planted cases and the gates of the audits in it. `make ci-local` left the gates of 10
  tasks, and the source tasks no longer rerun the suites of all earlier sources.
- **Groups that stay apart.** Supplier inquiries joined the operations group and not the crawlers,
  because the release would otherwise wait for supplier accounts. `constraint-discovery` stays small
  for the same reason. `program-dossier-profile` moved to `topic-investigations`, which keeps
  `space-programs` at 12 tasks.
- **Early trial.** `first-path-trial` uses Crossref, the only authorized source that the engine can request
  today. The response goes into the normal archive, because the request budget of the approval is kept
  there. Only the load is disposable.

Accepted costs:

- A combination of features can be broken between two audits.
- Dashboards of GDELT, AI and robotics, and distributed edge now also wait for
  `approve-space-source-enablement`, because space schedules and space dashboards share a milestone.
  Most work after the MVP also lists `review-microelectronics-samples`. The specification already
  puts the MVP first.
- The archive holds a capture of a real source from the trial on. A later change of an archive
  format has to convert it once.

Check the effect at the audit of `data-integrity`: the checks of an ordinary task should take about 15
minutes, and the audit should not need a second milestone to fix what it finds.

## Discovered work

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1 `src/kn/contracts/registry.py`, `src/kn/review/targets.py` (`data-contracts`) | Found while measuring the gates. Three database tests loaded 432 contract files and built the same metadata 15 times. Expected: once in a process. Impact: slow rebuilds and database tests. Root cause: no step keeps the result | Planned: `repeated-contract-loads`, with the time of all ordinary database tests before and after |

## Acceptance evidence

Status: accepted.

- `make ci-task BASE=77a713a`, which covers this change and the contract and key change of record
  0237: passed in 3 min 4 s with 3,305 unit tests and 39 database tests. The full gate of record
  0237 alone had taken 33 minutes.
- All 25 mapped database cases exist and can run in a task, 83 tests. A planted case that does not exist
  ends the gate. A changed heavy test and a changed InvenTree path are named as left to the milestone.
- The selection was checked by hand for prose, translations, identity, archive, keys, contracts,
  InvenTree, a changed, a deleted and a heavy test, and an empty diff. The tooling of the
  repository gets no tests.
- A comparison of the plan before and after found no changed text in the tasks that stayed, apart from
  `Requires`, `Human prerequisites` and the gates named above.
- `make lint-md` and `make lint-spec-plan` pass on the final text.
- `make ci-local`, `make ci-release` and `make test-inventree` did not run. The audit of
  `first-path` runs them.

## Task review

Not required, this is no group audit.

## Handoff

Tasks: 224 before (192 agent, 32 human) and 209 after (177 agent, 32 human). 17 audits left as tasks
of their own, and `first-path-trial` and `repeated-contract-loads` are new. Required audits: 34
before and 17 after. No capability changed its status. The next agent task is `superset-service`.
