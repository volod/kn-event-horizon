# Group Review Guide

One fresh reviewer checks a finished task group as part of its closing audit. The reviewer sees the
tasks, the specification and the code, and not the implementation conversations. The review looks for
defects in behavior; the gates cover style, types and links. Single tasks get no review agent.

## When a review is required

Run it once for each group audit whose group changed code under `src/` or `scripts/`. No other task
starts it. For a direct request it runs only when the user asks. Then send the request and its agreed
scope in place of the task ID, and the reviewer uses them as the contract.

## Start the review

Start it after the [direction check](planning-workflow.md#direction-check), when `make ci-release`
passes, and before the audit leaves the plan: `make plan-task` reads open tasks only.

The implementing agent starts the review itself, without asking the user. Use a new subagent with
an empty context, not a copy of the current session. In a tool without subagents, give the user
the request below for a new session and leave the audit open until the verdict arrives. Never claim
a review that did not run.

Send only this request, with the ID of the audit task, the revision before the first task of the group,
the record numbers of its tasks and the paths that keep or change data. Do not add a summary of the
changes or your own conclusions.

> Read docs/guide/task-review.md and follow its reviewer instructions for group audit TASK-ID.
> The group started from revision BASE, with task records RECORDS. Look first at PATHS.
> Report findings and a verdict. Do not edit the checkout.

Do not change the checkout while the review runs.

## Reviewer instructions

Review only. Do not edit files in the checkout, change services or data, or start another review.
Read first, and run a probe only for a concrete suspicion. Put probe scripts outside the checkout, and
remove them at the end. Copy the project files only to show that a doubtful test misses broken behavior:
change the copy and run that one test with `PYTHONPATH` set to the `src/` of the copy.

Collect the contract and the change. Of the task records read only the work contracts until the
verdict is written, because the rest holds the authors' conclusions:

```bash
make plan-task TASK=TASK-ID
git diff BASE -- . ':(exclude)docs/impl/records'
git ls-files --others --exclude-standard -- . ':(exclude)docs/impl/records'
```

Read each untracked file that the last command lists, and the callers and tests that the change
touches. Then check:

1. **Contract.** Each acceptance gate and each specification promise in the group's scope has code
   and a test that fails without it. Nothing outside the scope boundaries changed.
2. **Order and time.** Reordered, late, duplicate and simultaneous input gives the promised result.
3. **Recovery.** Interruption, retry, rerun and rebuild lose nothing and give the same result.
4. **Bad input.** Empty, partial, malformed and oversized data is refused or reported as promised,
   without damage to valid data.
5. **Scale.** No write or read repeats work over the whole history without a declared limit.
6. **Weak tests.** No test passes when the behavior it names is broken.

The author has already run `make ci-release`, so do not repeat it or a complete test tier. Run only the
tests that a suspicion needs.
Test caches written under `DATA_DIR` are not edits.

Skip a check that cannot apply to the change, and say so in one line. Do not report style.

Give each finding a severity, a file and line, the impact, and a reproduction: a command, a short
script or a failing test, with its output.

- `blocker`: the group cannot be accepted, for example a missed gate or lost data.
- `major`: a wrong result, a broken promise or an unusable failure path within the group's scope.
- `minor`: a limited defect that does not break a promise, or a weak test of a rule that
  [deserves a test](development.md#what-deserves-a-test).
  A missing test for an acceptance gate is a `blocker`.

Mark a suspicion that you could not reproduce `unverified`. End with one verdict: `pass` when no
blocker or major finding is open, otherwise `fail`. A review without findings is a valid result;
name the checks and commands that support it.

## Handle the findings

- Reproduce each finding. Fix every `blocker` and `major` finding under the
  [bug fix rule](development.md#what-deserves-a-test).
- Fix and verify a `minor` finding or link its owning plan task. Apply the
  [discovered work rules](planning-workflow.md#discovered-work) to findings outside the contract as
  well.
- Sort the findings by [root cause](planning-workflow.md#find-the-root-cause) before fixing or planning
  them. Several findings with one cause need one settled rule.
- Investigate each `unverified` report. Record evidence for a false alarm or link the plan task for
  further investigation. A failed reproduction alone is insufficient to reject a report.
- Run `make ci-task` and the affected acceptance checks again. Send the fixes of `blocker` and `major`
  findings to the same reviewer for a recheck of those fixes only. When the recheck finds such a defect
  that a fix caused, fix it and ask for the next recheck. An audit has at most five rechecks.
- If a `blocker` or `major` finding is still open after the fifth recheck, keep the audit open and report
  it to the user.

Record the reviewer model when known, the reviewed range, the verdict and each finding with its
disposition in the [audit record](../impl/records/README.md). Then continue the
[completion transition](planning-workflow.md#completion-transition).
