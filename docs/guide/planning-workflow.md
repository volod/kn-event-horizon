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

Change the workflow rules, session prompts and plan tools only in a change of their own. Its record
states the reason, the evidence and how to check the effect. A product task does not change them,
and a finding about them becomes a task or a question to the owner.

Follow [Discovered work](#discovered-work) for findings during planned work, direct requests and reviews.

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
open `Requires` entry when it lists priority in each lane. When all tasks of a lane wait, it names the
first one and what it waits for.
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
- Discovered in: [Record 0001](records/0001-example.md), D-1
- Dependencies: none.
- User-visible outcome: State what becomes possible or trustworthy.
- Scope boundary: State what is in scope and explicitly out of scope.
- Data and artifact paths: Name repository-relative or `$DATA_DIR` locations.
- Execution path: Name modules, fixtures, commands, and any declared run.
- Acceptance gates: State deterministic checks and the negative-result rule.
- Documentation target: [Current-state area](../impl/current.md#areas).
```

The plan integrity gate requires the fields above except `Discovered in`, which only a task from
[discovered work](#discovered-work) has. `Lane` and the prerequisite fields apply as
described in [Prerequisites and scheduling](#prerequisites-and-scheduling). Human tasks use a
human-lane status. Optional agent work follows all required agent work. Optional human work
follows required human work for the same capability.

## Ordering

Keep each delivery group's agent tasks together and name the group for an observable outcome.
The group's tasks can serve different capabilities. Keep the specification owner in each task's
`Serves` field. Place human tasks next to the preparation or handoff they gate, before any
dependent task. Keep required agent groups first and scan past blocked tasks for independent
ready work. MODEL and DELIVERY can occur in either order when dependencies permit it.

A delivery group is a milestone. Plan at most 12 agent tasks before its audit, so that a late
finding has few changes to search. Use fewer when more would make other work wait for an approval
that it does not need. Close a group that grows past that with its audit, and move the rest to a new
one.

End each group's agent work with `<group-id>-implementation-audit`. Its prerequisites cover every
open agent member, including measured runs, directly or through another member. A consumer in
another agent group requires the producing audit, directly or transitively. Name any human
decisions separately.
Keep a human approval that enables the group's own run inside that dependency path. Split fixture
delivery and external acceptance when one can be audited independently. Once only the audit
remains, keep its heading and run it against accepted records.

### Task and milestone checks

Later tasks can still change or remove what a task builds. So a task proves that its result works,
and the milestone proves that what stays is right.

| Step | Checks | Left out |
| --- | --- | --- |
| Task | A test of the main path and of each promised result, then `make ci-task` once | Full gates, review agent, search for rare cases |
| Bug found in a task | [Fix it there](#fix-it-now-or-plan-it) and rerun only the related tests | A full rerun after each fix |
| Milestone audit | The [direction check](#direction-check), then `make ci-release`, rare cases, the [group review](task-review.md) and the fixes, for what stays | Work on parts that change or go |
| Before the release | Recovery, security, performance and the whole path on the integrated model | |

**Exception.** A task that changes keys, identity, deletion or the raw archive also lists its
[failure cases](#failure-cases), and tests recovery and a repeated load of what it changes. A
mistake there spreads into everything that is built later, and a deleted original does not come
back.

Between two audits a combination of features can be broken without anyone knowing. Before a release
that is acceptable. One commit for each task keeps the search short.

`make test-superset` is in no gate, also not in `make ci-release`, because Superset is slow to
start. A milestone audit runs it when its group changed the service: `make ci-task` names it after
such a change. An ordinary task does not run it, unless the person asks.

An acceptance gate of a source task that names fixtures or replay covers the source of that task. The
audit reruns the suites of all sources.

### Sequence and test cost

Group work by outcomes that can be checked together. A task count does not establish safety. At each
group audit require `make ci-release` on the audited content. It reuses the recorded pass of
`make ci-local` when the tested inputs match. Explicit acceptance gates still apply.

- Define the observable failure and the smallest check that can expose it. Include a real
  transaction when persistence, isolation or permissions are at risk. Record any additional checks
  the selector misses.
- Leave the group gate to the audit, and do not name `make ci-local` as the gate of an ordinary task.
- Put the first run of a whole path early in a group, on realistic data. Parts that pass alone can still
  fail together.
- Keep separate checks for independent sessions, grants, constraints, upgrades and failed recovery.
  At acceptance also exercise one connected history through normal entry points, verify independent
  expected results and check durable inputs after replay.
- Before merge run `make ci`, which `make ci-task` includes. Only group audits and releases name
  `make ci-release` as a gate. A task that needs evidence from one heavy test or adapter names that
  check.
- [Split a task](#split-wide-tasks) that changes every contract, producer or consumer.
- List in `Requires` only tasks whose result is used. The written order already gives the sequence, and
  a needless entry makes one missing approval, curator or account hold up unrelated work.
- Place work that waits for a person after work of the group that does not.
- Keep a `Host: STRONG` task out of the path of earlier groups. Give it to the group that uses its
  result.

### Split wide tasks

Before planning a task, list the contracts, producers and consumers that it changes. When it touches
all of them, a small mistake repeats everywhere, the audit has too much to search, and one
reviewer cannot see the whole change. Split it into parts that each leave the project working:

1. The shared mechanism with one contract that uses it, and the regressions for the hard cases.
2. The other contracts, by owner, in parts that one review can cover. Order them by dependency.
3. The removal of the old form, with the check that finds any use that is left.

Parts 2 and 3 name the earlier part in `Requires`. When a mixed state cannot work, for example because
one key joins two contracts, move those contracts together and keep the others apart. If no part can
stand alone, say why in `Dependencies`. A checkpoint that only verifies every contract is not a wide
change, but its missing fixtures and fixes are work of their own.

## Implementation audits

### Direction check

An audit starts here, before any full test run. Perfecting a part that then changes is lost work.

1. Run the whole path of the milestone on realistic data, through the normal entry points.
2. Decide for each part: keep, change or drop. Use the result of the run, the specification and the next
   milestones. Name the evidence.
3. [Ask the owner](#ask-for-a-decision) before a change of direction or the removal of a promise.
   Update the specification and the plan.
4. Put a large change into plan tasks before the audit, and continue after them. Remove dropped
   parts with their tests.

Then add the missing tests of data integrity and public contracts for what stays, and do the checks below.

### Audit checks

Each required group has a required closing audit. An optional extension has an audit with the
same optional status and must pass it to claim acceptance of that extension. Compare the group
with the owning spec sections, the actual normal entry point and named downstream consumers.
Reproduce the member acceptance gates, including measured results and required human evidence.
For human decisions and one-time external writes, verify the recorded approval, receipts and
read-back evidence. Repeat a live operation only within its authorization. Document remaining
uncertainties, supported limits and conditions for re-evaluation.

Apply the [discovered work rules](#discovered-work) during implementation and audit. Give each
finding a severity, affected consumer and owner. Insert prerequisite fixes before the audit and add
their IDs to its `Requires`. A blocker keeps the audit open. Fix or plan nonblocking findings under
the same rules, and gate affected consumers where necessary. A clean audit records commands, results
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
| Fixed | An in-scope defect is fixed in the audit under the [bug fix rule](development.md#what-deserves-a-test). |
| Scheduled | Link the new or updated task in the owning group, including the acceptance check. Add its ID to `Requires` for tasks that depend on it. |

Fix confirmed in-scope findings before closing the audit. Keep blockers and major findings open
until verified. Schedule missing promised behavior, quality improvements and investigations under
the same rules. Follow [Choose the work contract](#choose-the-work-contract) before changing product
promises. Record the before and after task counts like any other plan change.

## Record file naming

Name each task record `NNNN-<group>-<task-id>.md`. Use the next unused four-digit sequence
from the [records index](../impl/records/README.md), starting at `0001`. For planned work, use
the capability ID as `<group>` and the plan task ID as `<task-id>`. For ad hoc work, use
`adhoc` as `<group>` and a descriptive lowercase slug as `<task-id>`.

Copy the [record template](../impl/records/template.md), add the new file to the index in
sequence order, and advance the next unused sequence in the same change. Keep each assigned
number for the life of its record. The index (`README.md`) and `template.md` are unnumbered.

## Failure cases

A task under the [exception](#task-and-milestone-checks) for keys, identity, deletion and the raw
archive lists its failure cases in the task record before coding. A milestone audit lists them for
every part that stays. Another task tests its main path and its acceptance gates, and leaves these
cases to the audit.

Read the task, its specification section and the code it touches first. Give
each area at least one concrete case with the promised result and the test that shows it, or one
line on why it does not apply. These cases protect data integrity or a promise of the task, so they
[deserve a test](development.md#what-deserves-a-test):

- **Order and time.** Input arrives reordered, late, twice or at the same time.
- **Recovery.** The work is interrupted, retried, rerun or rebuilt.
- **Bad input.** Data is empty, partial, malformed or oversized.
- **Scale.** The history or the batch grows, and work repeats over all of it.

Take the promised result from the task or the specification. If neither gives one, settle it before
coding, and ask the owner when it changes a product promise. Write these tests first and check that
each one fails for the expected reason. A case that the current code already handles keeps its test.
Add cases found during implementation to the list.

List cases of the behavior that this task promises, on the paths that it changes. A case outside the
scope boundary is a [finding](#discovered-work) to fix when small or to plan, not a reason to widen the
task. Before the
first release a file, journal or package in an earlier development format is no failure case.

No reviewer repeats this work for a single task. The [group review](task-review.md) checks the same areas
for the whole group.

## Discovered work

Record each bug, issue or problematic corner case under **Discovered work** in the task record as
soon as you find it. Give it a stable ID. Capture the affected capability and code path, the input
or steps that trigger it, expected and observed behavior, evidence and impact. For direct work
without a record, put this context in the owning plan task or the report of the verified fix. Do not
search outside the requested scope for more, but resolve everything that you meet.

Before closing, give every finding one of two outcomes.

- **Fixed and verified.** Fix in-scope issues and small ones outside the scope in the current task.
  For a bug, follow the [bug fix rule](development.md#what-deserves-a-test). Record the change and
  the check that now passes.
- **Tracked in the forward plan.** For every unresolved finding, create a task in the
  [forward plan](../impl/plan.md) or update the open task that already owns it. First
  [find the root cause](#find-the-root-cause). Preserve the
  evidence and add a concrete acceptance check for each finding. Split independent fixes when they
  need different owners or gates. Link the task ID from the finding. Cite the record and the
  finding IDs in the `Discovered in` field of a new task, which `make plan-status` counts.

Report each finding with its verification result or the new or updated task ID. A follow-up cannot
satisfy a failing acceptance gate. Keep the affected task open until its gates pass.

### Fix it now or plan it

Documentation alone never resolves a finding, because nobody is expected to read it and act. Every
finding ends in a fix or in an open task that an agent can take:

- **Default: fix it in the current task, also outside its scope boundary.** The task already has the
  context, and a later one has to build it again. This holds while the cause is known and the fix
  changes no product promise, contract, stored format or migration outside the task. Rerun only the
  related tests. Record it in one row. If the fix grows beyond that, take it back and plan it.
- **Large, or a change of the design: put it into a bugfix task of at most medium size.** One
  session can finish a medium task and one review can cover it. Collect related findings of one
  capability or one cause in one task, and add to the open bugfix task of that capability while it
  stays medium. Start another one, or [split the task](#split-wide-tasks), when it does not. Do not
  open a task for each small finding.
- **Needs a person: [ask at once](#ask-for-a-decision).** A remark in a report, a record or a page is
  not a question.

A [current-state page](../impl/current.md) lists a defect under `Known limitations`, with the ID of
its open task. Everything else goes under `Boundaries`: a case that the specification excludes and
the product refuses or reports, or a cost or a fact of the environment that a reader has to know. A
result that is wrong, lost or silent is never a boundary. `make lint-spec-plan` refuses a limitation
without an open task.

### Ask for a decision

When work needs a decision that only a person can make, ask the operator as soon as it comes up, while
the context is fresh. Do not collect decisions for the final report. First settle what the request, the
specification, the code or a sensible default already answers.

- Ask with the question tool of the agent, or in a message that ends with the question. State the
  finding, its effect and the exact choice in a few sentences that stand on their own.
- Offer the possible answers with their consequences, the recommended one first. Always add the option
  **Create a human task**, so that the operator can decide later.
- After an answer, continue with it in the current task, and record the decision and its reason.
- An answer can rest on a mistake or on missing context. When significant evidence speaks against it
  and its reason does not cover that evidence, ask once more: give the details and explain how the
  decision affects the product. The answer to that question is final. The latest decision wins, also
  over the specification, which changes with it.
- When the operator chooses the human task, gives no answer or is not there, as in a run without a
  terminal, plan a `Lane: HUMAN` task. It holds the question, the evidence, the options, the
  recommendation and what follows from each answer. Link it from the finding, name it under the
  prerequisites of the work that waits for it, and continue with everything that does not.

Approval of an external or irreversible action always needs an answer. No default and no human task
replaces it.

### Find the root cause

A finding shows a symptom. Before you plan a task for it, answer these questions in order:

1. **Does anything use the behavior?** Read the specification section, and find the callers and the
   work that needs the result before the first release. If nothing does, plan one task that removes
   the behavior or refuses its input with a clear error, and lists every finding that this resolves.
   Do not add a case for each unusual input. Removing a promise changes the product, so
   [ask first](#ask-for-a-decision) unless the owner already decided it, and amend the specification.
2. **Does an open task or an earlier finding have the same cause?** Then one task settles the rule for
   all of them. Update the open task. Do not add a second one for another symptom.
3. **Does the finding come from a fix of an earlier finding, or does `make plan-status` name the
   capability for a design review?** Then the design is not settled, and one more fix will find one
   more case. Plan a task that lists every state and event of the rule with the promised result,
   writes the list into the specification and tests all of it. If the open tasks turn out to have
   separate causes, say so in the record and continue with them.

A task that covers several findings keeps the evidence and an acceptance check for each. This rule
decides what the task is. It never decides that a defect stays: every finding is still fixed or
planned. A promised case gives the right result, and an input outside the promise is refused with a
clear error and changes nothing.

### Task threshold

Every unresolved issue requires plan work, including minor defects, unusual inputs, intermittent
failures, gaps in checks and issues found while fixing tooling. Severity and likelihood guide
priority. Never drop a finding or leave it only in a record, a known limitation or a proposal.

If the cause or fix is unclear, plan an investigation with the evidence, a reproduction attempt and
a check that will resolve the question. A passing retry alone does not disprove a failure. Close a
false alarm only with evidence showing why the reported problem cannot occur or why the behavior is
correct.

If a well-supported negative result is acceptable, use `Research: yes` and follow
[Closed research](#closed-research). For a new product promise, follow
[Choose the work contract](#choose-the-work-contract). A feature idea alone is not a defect. If an
issue needs a human decision, [ask for it](#ask-for-a-decision) and keep the issue linked until
resolved.

### Place a new task

The audit of a group waits for every task in it, and later groups wait for the audit. Therefore:

- Use the open group whose own outcome the defect breaks, not the group of the task that found it.
  Without one, add a group for the affected outcome, or use the next open group that depends on the
  affected behavior or measures it.
- Name the task in the `Requires` of a consumer only when that consumer uses the result.
- Place the task after the planned work of that group and before its audit, unless a planned task
  depends on the fix.
- Place it first in the plan only when the defect makes a required check unreliable, or damages data
  on a path in use.

The number of tasks is no goal. If several tasks close without reducing it, report the cause and apply
[Find the root cause](#find-the-root-cause). Always track unresolved findings regardless of task
counts.

## Completion transition

Before reporting completion:

1. Capture the initial counts with `make plan-status` before editing the plan.
2. Run the declared acceptance checks. Record exact commands, results, and any outstanding gate.
   A declared research negative can satisfy acceptance when the evidence supports it.
3. For a group audit, do the [direction check](#direction-check) before the full gates. Then run the
   [group review](task-review.md) in a fresh subagent and resolve its findings while the audit is
   still in the plan. An ordinary task needs no review agent.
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
7. Run `make ci-task` on the resulting tree. When only prose changed since its last pass, it checks the
   Markdown and the plan: run `make lint-md` and `make lint-spec-plan` for that.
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
