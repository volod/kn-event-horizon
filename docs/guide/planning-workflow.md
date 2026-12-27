# Planning Workflow Guide

The documentation lifecycle keeps product intent, future work, and available behavior separate.

## Choose the work contract

- For a named plan task, run `make plan-task TASK=<id>`, which prints the task and its owning
  specification section. Read the current-state page, verify the prerequisites, and open a
  [task record](../impl/records/README.md) before implementation.
- For an ordinary fix or maintenance request, use the request and the existing specification as
  the contract. Create a record when the work needs a durable handoff.
- Before opening a research task, check the
  [closed-research register](../impl/future-research.md). A closed question reopens only when its
  reopening condition holds. See [Closed research](#closed-research).
- For a new capability, define the operator problem, boundary, evaluation, and valid negative
  result in the [specification](../design/spec.md#extending-this-specification). Register the
  capability and plan its work before editing production code. Amend the owning section when
  changing an existing product promise.

Review findings against the work contract. Fix in-scope findings, attach concrete follow-up to
the owning open task or create one, and route new capabilities through the specification. Include
observed behavior, impact, and an acceptance check when scheduling an unfixed bug.

## Task lanes

The forward plan uses one **Implementation Tasks** section. Tasks default to the agent lane
when an agent can reach acceptance using repository fixtures, deterministic tools, or an
authorized non-interactive run.

- `CLEAR`: code, tests, and docs can finish locally.
- `RUN NEEDED`: implementation is deterministic, but acceptance includes a declared heavier run.

Use `Lane: HUMAN` when acceptance itself needs a person or authority unavailable to an agent.

- `BLOCKED BY HUMAN`: an agent can prepare support, but a human-provided artifact gates completion.
- `HUMAN-GATED`: the outcome is human judgment, authorization, private access, or spend approval.

Add `Research: yes` when the path is uncertain and a well-supported negative result is acceptable.
Research tasks still need scope and acceptance criteria. A negative result, including "not at this
scale", leaves the plan as a section in the [closed-research register](../impl/future-research.md)
that states what would reopen the question.

## Prerequisites and scheduling

Use the optional `Requires` field for open tasks that must leave the plan before work can start.
List backticked task IDs separated by commas. IDs can refer to either lane. The integrity check
rejects missing IDs, cycles, and required tasks that depend on optional work.
Every prerequisite must appear before its dependents in the written sequence, including when
the tasks belong to different lanes. For each agent task with open human prerequisites, list all
human tasks reachable through its `Requires` chain under `Human prerequisites`. The plan check
rejects missing and stale entries. An approval stays in the human lane and applies to its
declared scope.

```markdown
- Requires: `prepare-fixtures`, `approve-inputs`
- Human prerequisites: `approve-inputs`
```

Use the required `Dependencies` field for external inputs, manual prerequisites, or evidence
needed at acceptance. Use `none.` when there is no additional prerequisite. A human-lane task
should name the specific input, decision, or authorization required and what an agent can prepare.

Both prerequisite lists can continue on the next line with two spaces of indentation.

`make plan-status` reports how many agent tasks have human prerequisites. It skips tasks with an
open `Requires` entry when it lists priority in each lane.
Check the `Dependencies` field and the task's acceptance gates before starting.

Tasks can label contracts and fixture-based storage work `Execution stage: MODEL`. Other work
defaults to DELIVERY. These labels describe the work for reporting. Dependencies and the order
of delivery groups determine when it can start.

Add `Host: STRONG` to a task whose declared run needs more memory or time than a weak computer has: one
with less than 24 GiB of memory in total. On a weak computer `make plan-status` and `make plan-prompt`
offer every other ready task first. On a strong one the field changes nothing.

## Task shape

Task ids are stable lowercase slugs. A task heading may end with `(optional)`. Use this structure:

```markdown
### Delivery group name -- `group-id`

#### stable-task-id

Describe the unresolved operator problem in present or future tense.

- Serves: `capability-id` -- [Specification section](../design/spec.md#section)
- Agent status: CLEAR
- Execution stage: DELIVERY
- Dependencies: none.
- User-visible outcome: State what becomes possible or trustworthy.
- Scope boundary: State what is in scope and explicitly out of scope.
- Data and artifact paths: Name repository-relative or `$DATA_DIR` locations.
- Execution path: Name modules, fixtures, commands, and any declared run.
- Acceptance gates: State deterministic checks and the negative-result rule.
- Documentation target: [Current-state area](../impl/current.md#areas).
```

The plan integrity gate requires the fields above. `Lane` and the prerequisite fields apply as
described in [Prerequisites and scheduling](#prerequisites-and-scheduling). Human tasks use a
human-lane status. Optional agent work follows all required agent work. Optional human work
follows required human work for the same capability.

## Ordering

Keep each delivery group's agent tasks together and name the group for an observable outcome.
The group's tasks can serve different capabilities. Keep the specification owner in each task's
`Serves` field. Place human tasks next to the preparation or handoff they gate, before any
dependent task. Keep required agent groups first and scan past blocked tasks for independent
ready work. MODEL and DELIVERY can occur in either order when dependencies permit it.

End each group's agent work with `<group-id>-implementation-audit`. Its prerequisites cover every
open agent member, including measured runs, directly or through another member. A consumer in
another agent group requires the producing audit, directly or transitively. Name any human
decisions separately.
Keep a human approval that enables the group's own run inside that dependency path. Split fixture
delivery and external acceptance when one can be audited independently. Once only the audit
remains, keep its heading and run it against accepted records.

### Sequence and test cost

Group work by outcomes that can be checked together. A task count does not establish safety. At each
group audit require `make ci-release` on the audited content. It reuses the recorded pass of
`make ci-local` when the tested inputs match. Explicit acceptance gates still apply.

- Define the observable failure and the smallest check that can expose it. Include a real
  transaction when persistence, isolation or permissions are at risk. Record any additional checks
  the selector misses.
- Leave the group gate to the audit. `make ci-task` runs every unit test and every named transaction
  case for shared storage, migrations, journals, privilege changes or unclear impact. A defect that only
  another service test shows is found at the audit; before a release that is acceptable.
- Keep separate checks for independent sessions, grants, constraints, upgrades and failed recovery.
  At acceptance also exercise one connected history through normal entry points, verify independent
  expected results and check durable inputs after replay.
- Before merge run `make ci`. Only group audits and releases name `make ci-release` as a gate. A task
  that needs evidence from one heavy test or adapter names that check.
- [Split a task](#split-wide-tasks) that changes every contract, producer or consumer.
- List in `Requires` only tasks whose result is used. The written order already gives the sequence, and
  a needless entry makes one missing approval, curator or account hold up unrelated work.
- Place work that waits for a person after work of the group that does not.
- Keep a `Host: STRONG` task out of the path of earlier groups. Give it to the group that uses its
  result.

### Split wide tasks

Before planning a task, list the contracts, producers and consumers that it changes. When it touches
all of them, a small mistake repeats everywhere, every check widens to the whole suite, and one
reviewer cannot see the whole change. Split it into parts that each leave the project working:

1. The shared mechanism with one contract that uses it, and the regressions for the hard cases.
2. The other contracts, by owner, in parts that one review can cover. Order them by dependency.
3. The removal of the old form, with the check that finds any use that is left.

Parts 2 and 3 name the earlier part in `Requires`. When a mixed state cannot work, for example because
one key joins two contracts, move those contracts together and keep the others apart. If no part can
stand alone, say why in `Dependencies`. A checkpoint that only verifies every contract is not a wide
change, but its missing fixtures and fixes are work of their own.

## Implementation audits

Each required group has a required closing audit. An optional extension has an audit with the
same optional status and must pass it to claim acceptance of that extension. Compare the group
with the owning spec sections, the actual normal entry point and named downstream consumers.
Reproduce the member acceptance gates, including measured results and required human evidence.
For human decisions and one-time external writes, verify the recorded approval, receipts and
read-back evidence. Repeat a live operation only within its authorization. Document remaining
uncertainties, supported limits and conditions for re-evaluation.

Record findings when discovered during implementation as well as during the audit. A finding outside
the audited group follows the [task threshold](#task-threshold). For each, give a stable ID,
severity, evidence, affected consumer, owner and disposition. Fix in-scope defects with a failing
regression. Give deferred bugs, specified features and quality improvements that meet the threshold
a forward task with a concrete acceptance check and link its ID from the finding. Route new product
promises through specification review. Insert prerequisite fixes before the audit and add their IDs
to its `Requires`. A blocker keeps the audit open. For nonblocking follow-ups, gate affected
consumers where necessary and document the residual risk. A clean audit records commands, results
and the boundaries actually checked.

The audit requires `make ci-release` on the audited inputs. It reuses a recorded group pass for
identical inputs. Task checks are focused, so a failure can come from any change since the last
group pass. `make plan-task` reports whether the recorded digest covers the current inputs. Rerun
after fixes that change those inputs and verify any additional group-specific gates. Record each
gate once when the same execution covers several tasks.

The record gives each check a result:

1. **Implementation validation.** Every acceptance gate of the group's accepted tasks reproduces on
   the current tree from the commands in their records. The current-state page matches the actual
   commands, interfaces, paths, and error codes.
2. **Specification conformance.** Each promise, integrity rule, boundary, and evaluation item of
   the owning specification section maps to code and a test, or is listed as a gap. No behavior
   exists outside the boundary. Contracts and interfaces that other groups consume match what
   those groups expect.
3. **Design scope.** Each decision that would be expensive to change later is listed with its
   reason: identifiers, contract and file layouts, CLI and error-code surfaces, extension points,
   and the seams that later groups use. Changes that the specification already names, such as new
   sources, domains, counterparts, releases, locales, scale targets, and release migration mode,
   fit by extension without a breaking change.
4. **Corner cases.** Empty, missing, duplicate, out-of-order, partial, oversized, malformed, and
   hostile input; time zones and clock skew; Unicode and bilingual text; interruption, retry, and
   concurrent runs; rerun idempotency; and a rebuild from durable inputs with identical results.
   Each case has a test or a recorded reason why it cannot occur.
5. **Best practices.** The [project rules](../../AGENTS.md) and the practices of the group's
   tools: typing, cohesive modules, named constants, logging, secret handling, ASCII, pinned
   dependencies, deterministic network-free tests, failure-path coverage, least privilege, input
   validation, observability, and declared performance budgets.
6. **Debt.** Parallel implementations of one rule, dead code, skipped or weakened checks, open
   `TODO` notes, and tests that assert internals instead of behavior.

Each finding gets an ID, a severity (`blocker`, `major`, or `minor`), evidence (a file and line, a
command and its output, or a failing test), and one disposition:

| Disposition | Rule |
| --- | --- |
| Fixed | An in-scope defect is fixed in the audit, starting from a failing regression test. |
| Scheduled bug | A defect too large for the audit becomes a plan task in the owning group, with observed behavior, impact, and an acceptance check. |
| Scheduled feature | A missing behavior that the specification already promises becomes a plan task with its operator problem. Tasks that need it gain a `Requires` entry. |
| Specification change | A change to a product promise follows [Choose the work contract](#choose-the-work-contract) before any task is planned. |
| Quality improvement | Schedule a measurable reliability, maintainability or verification improvement with an owner and acceptance check. |
| Research | An uncertain path becomes a task with `Research: yes`. |
| Accepted | A risk kept on purpose is listed under known limitations on the current-state page, with its reason and what would reopen it. |

A `blocker` is never accepted. An audit fixes defects and schedules the rest; it does not add
features or refactor without a finding. A finding owned by another group is scheduled in that
group. Record the before and after task counts like any other plan change.

## Record file naming

Name each task record `NNNN-<group>-<task-id>.md`. Use the next unused four-digit sequence
from the [records index](../impl/records/README.md), starting at `0001`. For planned work, use
the capability ID as `<group>` and the plan task ID as `<task-id>`. For ad hoc work, use
`adhoc` as `<group>` and a descriptive lowercase slug as `<task-id>`.

Copy the [record template](../impl/records/template.md), add the new file to the index in
sequence order, and advance the next unused sequence in the same change. Keep each assigned
number for the life of its record. The index (`README.md`) and `template.md` are unnumbered.

## Failure cases

A planned task that changes code under `src/` or `scripts/` lists its failure cases in the task
record before coding. Read the task, its specification section and the code it touches first. Give
each area at least one concrete case with the promised result and the test that shows it, or one
line on why it does not apply:

- **Order and time.** Input arrives reordered, late, twice or at the same time.
- **Recovery.** The work is interrupted, retried, rerun or rebuilt.
- **Bad input.** Data is empty, partial, malformed or oversized.
- **Scale.** The history or the batch grows, and work repeats over all of it.

Take the promised result from the task or the specification. If neither gives one, settle it before
coding, and ask the owner when it changes a product promise. Write these tests first and check that
each one fails for the expected reason. A case that the current code already handles keeps its test.
Add cases found during implementation to the list.

No reviewer repeats this work for a single task. The [group review](task-review.md) checks the same areas
for the whole group.

## Discovered work

Work on a task can turn up defects, ideas and questions beyond its scope boundary. Fix defects inside
the boundary as part of the task. Note everything else under **Discovered work** in the task record
when it is found, with its evidence and the capability it affects, and continue the task. Do not
search for more outside the boundary. Before the task closes, give each note one outcome:

- a new acceptance check on the open task that already owns it, or a forward task with its operator
  problem and an acceptance check when the note meets the [task threshold](#task-threshold);
- a task with `Research: yes`, unless the
  [closed-research register](../impl/future-research.md) already answers the question and its
  reopening condition does not hold;
- a specification change through [Choose the work contract](#choose-the-work-contract) when it
  adds or changes a product promise;
- dropped, with one line on why and, for a real but unreached defect, what would reopen it. This is the
  normal outcome of a note below the threshold. When a reader of the current-state page needs to know
  the limit, list it there under known limitations.

Link each new task ID from its note. In the final report, list each new task with the threshold
condition that it meets, so the owner can reorder or remove it. Change code for a note only in its own
task.

### Task threshold

A note becomes a forward task only when its evidence shows one of these:

- a promise of the specification or an accepted gate is broken for input that a current source,
  command or consumer produces;
- data is lost, wrong or disclosed on such a path;
- a required check fails, or passes and fails without a change.

An extreme value that no source sends, a cost at a size that no declared budget or fixture reaches, an
unused mechanism, and a gap in a check that hides no current defect are below the threshold. The owner
can keep a task below it; record the reason in the task.

A task that itself came from discovered work names the note in its `Dependencies`. When such a task is
about documentation checks, test tooling or other project tooling, its own notes become tasks only
after the owner approves them. List them in the final report as proposals.

### Place a new task

The audit of a group waits for every task in it, and later groups wait for the audit. Therefore:

- Use the open group whose outcome the defect breaks. Without one, use the next open group that
  depends on the affected behavior or measures it.
- Place the task after the planned work of that group and before its audit, unless a planned task
  depends on the fix.
- Place it first in the plan only when the defect makes a required check unreliable, or damages data
  on a path in use.

The plan should shrink as work is accepted. When several tasks in a row close without lowering the
count, report it to the owner with the cause before adding more.

## Completion transition

Before reporting completion:

1. Capture the initial counts with `make plan-status` before editing the plan.
2. Run the declared acceptance checks. Record exact commands, results, and any outstanding gate.
   A declared research negative can satisfy acceptance when the evidence supports it.
3. For a group audit, run the [group review](task-review.md) in a fresh subagent and resolve its findings
   while the audit is still in the plan. An ordinary task needs no review agent.
4. Update current-state docs with interfaces, locations, verification methods, and durable findings.
   Give each [discovered work](#discovered-work) note its outcome.
5. For a research task that closes negative, add its section to the
   [closed-research register](../impl/future-research.md) in the same change that removes the task
   from the plan, and link the section from the record. A task that reopened a closed question
   rewrites or removes that section as described in [Closed research](#closed-research).
6. Remove the accepted task and its ID from downstream `Requires` fields. Refresh the
   `Human prerequisites` lists of affected agent tasks using their remaining dependency chains.
   Add links to current facts in `Dependencies` where useful. Mark a newly available capability
   `shipped` and link its current documentation.
7. Run `make ci-task` on the resulting tree, including Markdown lint and spec-plan integrity.
   Capture the final counts and close the record when all gates pass.
8. Review the diff and report verification, count changes, affected capabilities, and open gates.

Keep routine run evidence in the record and durable implementation facts in current state.

## Closed research

The [closed-research register](../impl/future-research.md) keeps questions that stopped with a
decision. Its header defines the section shape. A section links the evidence in its record and
current-state pages rather than restating it, and its reopening condition is something a
measurement or an outside change can satisfy.

To reopen a closed question once its condition holds, open a task with a new id; the closed id stays
on the register heading. Link the register section from its `Dependencies` and keep the listed dead
directions out of its scope. When that
task is accepted, update the register in the same change so it never contradicts current state:

- if the task ships the behavior, remove the section and point links to it at the new record;
  `make lint-doc-links` lists any that remain;
- if the task closes negative again, rewrite the section under its original heading so existing
  links resolve, link the new record from the answer, and add the newly closed directions.

A `- Reopening task:` line names the open plan task that owns a reopening path, usually a
human-lane task waiting for an authorization or input. When that task leaves the plan,
`make lint-spec-plan` fails until the section names the follow-up research task or is rewritten.
