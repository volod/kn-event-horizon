# Scope control and exchange scope

## Work contract

Direct request of the project owner. The number of planned tasks kept growing, and the owner asked
for the cause, then for the needed plan tasks and for new workflow rules here and in the project
template. Their decisions:

- No KN instance exists until the release, which follows all the planned tasks. Backward compatibility
  and exchange between instances are not needed for now.
- Documentation alone is no solution, because human attention is limited. A small bug is fixed in the
  current task, also outside its scope, and the others are collected in bugfix tasks of at most medium
  size.
- Correctness and integrity come first. Every bug or design problem is fixed, or gets a task to fix or
  investigate it. The number of tasks is not the problem. Rules that widen the scope can be.

This record replaces the reason for the task threshold of
[record 0152](0152-adhoc-task-growth-control.md). Findings are not dropped by a threshold.

## Findings about the growth

Measured from the revisions of `docs/impl/plan.md` in small task commits.

| Period | Closed | Added | Added for each closed task |
| --- | --- | --- | --- |
| Until 20 December | 94 | 21 | 0.2 |
| 22 to 26 December, before the threshold | 20 | 26 | 1.3 |
| Threshold in force, 26 and 27 December | 10 | 7 | 0.7 |
| After its removal | 11 | 18 | 1.6 |

- The main cause is the workflow. Each finding became its own task with its own small fix, nobody asked
  whether the behavior was needed or whether the findings had one cause, and each task searched the
  neighborhood of its fix for more. Chains of discovered tasks are up to seven deep.
- It fed on a real design gap. The rules for identities, issuers, merges and corrections between
  instances were never settled. 23 of the 59 tasks added since 20 December serve `data-interchange`.
- The package import grew from 1,279 to 2,440 lines. No planned task uses it, and the InvenTree exchange
  shares only helpers with it.
- The InvenTree integration is not a cause: 5 of the 59 tasks. The quality of earlier work is a smaller
  one: `merged-object-facts` was a defect on a path in use that the earlier checks missed.
- The threshold was removed inside a product task (record 0164), without its reason.

## Implementation and decisions

Workflow, here and in the project template:

- [Find the root cause](../../guide/planning-workflow.md#find-the-root-cause) comes before a new task:
  remove or refuse what nothing uses, plan one task for one cause, and review the design after repeated
  findings. It never lets a defect stay.
- A task tests what it promises and does not search outside for more.
  [What it meets](../../guide/planning-workflow.md#fix-it-now-or-plan-it) it fixes when small, or
  adds to a bugfix task that collects related findings.
- `record_outcomes.py` refuses an accepted record with a finding that is neither fixed, a false
  alarm nor owned by a known task. It covers the records from 0169 on, because earlier ones describe
  a fix in other words.
- A new task has a `Discovered in` field. `make plan-status` and `make plan-task` ask for a design review
  when one capability has four such open tasks in one group (`plan_design.py`). It is a signal, not
  a limit.
- `AGENTS.md`, the session prompts, the record template and the group review name the same rules. No
  code reads an earlier development format. Workflow rules change only in a change of their own.

A run of the signal over the plan revisions since 18 December gives one alarm: `data-interchange` in
`compact-keys`, from the commit of `unknown-package-subject` on, eight tasks before this record. No other
capability reaches the number.

Product scope: the [specification](../../design/spec.md#data-interchange) now excludes exchange
between KN instances and deltas. The contract, the full export, validation, diffs and the InvenTree
exchange stay.

| Earlier open task | Now |
| --- | --- |
| `merged-object-facts` | `identity-change-effects`, which settles every identity change and everything that depends on it |
| `own-export-after-review`, `restored-object-replay`, `import-producer-correction`, `identifier-issuer-exchange`, `package-new-object-decisions`, `delta-late-changes` | `instance-exchange-removal` ends them. The optional `instance-exchange-design` keeps their evidence |
| `natural-key-export`, `public-identifier-spellings` | Kept for the full export and for ordinary sources, in the new group |

`exchange-free-coverage` comes first, because InvenTree, reviews and the export share helpers with the
import, and the group history loads its records from packages. The new group `identity-effects` stands
before `compact-keys`, whose audit waits for it: every domain pipeline writes facts through these rules.

## Discovered work

Two temporary probes ran on the test database with the scripted InvenTree instance and a planted
ordinary source, and were removed.

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |
| D-1, `ingestion-engine`, `load_records` | An organization with only a name is retired, or retired and restored. The next fetch, changed or unchanged, refuses the whole batch with `ReviewNeeded: integrity_lost`, and no review item exists. An unchanged repeat of the same observation stops with an unhandled `UnlinkedRecord`. Without the retirement all four loads succeed. Expected: only the record of a retired object stays out, and a restored object receives its records. The InvenTree import does both. Root cause: retirement closes the links, and no rule says what a restoration or a later record does | New task `retired-record-loads`: the other records load, and a restored object gets its claims once |
| D-2, `object-identity`, `lifecycle.submit` | Found while sorting the tasks: the specification gives the states of an object, but no effect of a change on facts, bindings, plans, reviews and exports. `merged-object-facts` is one symptom | New task `identity-change-effects`: a table in the specification, with a test for every cell |
| D-3, `data-interchange`, plan text | `natural-key-export` said that `read_snapshot` fails after an InvenTree import. A probe read it for three audiences without an error, so InvenTree plans are not affected. `kn interchange export` fails with `E_CONTRACT` as described | Fixed: the task names the command and the unaffected path |
| D-4, `ingestion-engine`, `engine-identity-decisions` | The task was found by reading the code. The probe of D-1 confirms the refused batch without a review item | Fixed: the task cites the observation |
| D-5, all current-state pages | 131 known limits, of which 15 name an open task. Defects among them wait for a reader. Root cause: the rules allowed a limit without a task | New task `documented-limits-sweep`: every limit gets a result, and a check refuses a new one without a task |
| D-6, `docs/impl/current.md` | The page still said that InvenTree apply can overwrite an owner edit made after planning. `stale.py` keeps such an edit since record 0165, and `test_stale_edits.py` covers it | Fixed: the sentence is removed |
| D-7, `make ci` in the template | The environment lacked `pytest-xdist` after a change of the lock file, and the gate stopped late with `unrecognized arguments: -n` | Fixed: the environment is synced, and `make env-check` runs first in both repositories and names `make bootstrap`. It failed before the sync and passes after it |

## Acceptance evidence

Status: accepted.

- `tests/quality/test_plan_design.py` and the changed prompt test fail without the code and pass
  with it, in both repositories.
- `make ci-task` passes here, with `lint-spec-plan`, `lint-doc-links` and `lint-md` without a finding.
- `tests/quality/test_record_outcomes.py` refuses planted outcomes such as `Documented as a known
  limitation`, `Reported to the owner` and an unknown task ID.
- `make ci` passes in the project template.
- Not run: `make ci-local`, `make ci-release` and `make test-inventree`. No product code changed.

Check the effect after the next 10 closed tasks: no chain of discovered tasks is deeper than two
without a design task, no task hardens behavior outside the specification, and no page has a new
limit without a task.

## Task review

Not required: a direct request outside the plan.

## Handoff

Before: 171 tasks, 149 agent, 22 human; CLEAR=134. After: 173 tasks, 151 agent, 22 human; CLEAR=136.
Seven tasks left the plan and nine joined, two of them optional. `data-interchange` stays shipped
with a smaller promise. Priority agent task: `exchange-free-coverage`.
