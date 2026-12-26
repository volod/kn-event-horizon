# Task Review Guide

A fresh reviewer checks each planned code task before it is accepted. The reviewer sees the task,
the specification and the code, and not the implementation conversation. The review looks for
defects in behavior; `make ci-task` covers style, types and links.

## When a review is required

Review a plan task that changes code under `src/` or `scripts/`. Skip the review for:

- documentation, studies and specification work;
- version pins that change no code;
- group audits, which are reviews themselves and stay required;
- direct requests outside the plan, unless the user asks for a review. Then send the request and
  its agreed scope in place of the task ID, and the reviewer uses them as the contract.

A skipped review is named in the task record with its reason.

## Start the review

Start it after the acceptance checks and `make ci-task` pass, and before the task leaves the plan:
`make plan-task` reads open tasks only.

The implementing agent starts the review itself, without asking the user. Use a new subagent with
an empty context, not a copy of the current session. In a tool without subagents, give the user
the request below for a new session and leave the task open until the verdict arrives. Never claim
a review that did not run.

Send only this request, with the task ID and the revision the work started from. Do not add a
summary of the change or your own conclusions.

> Read docs/guide/task-review.md and follow its reviewer instructions for task TASK-ID.
> The work started from revision BASE. Report findings and a verdict. Do not edit the checkout.

Do not change the checkout while the review runs.

## Reviewer instructions

Review only. Do not edit files in the checkout, change services or data, or start another review.
Put probe scripts and temporary copies outside the checkout, and remove them at the end. To check
whether a test notices broken behavior, change a temporary copy of the project files, including
untracked ones, and run its tests with `PYTHONPATH` set to the `src/` of the copy.

Collect the contract and the change. Leave the task records out until the verdict is written,
because they hold the author's conclusions:

```bash
make plan-task TASK=TASK-ID
git diff BASE -- . ':(exclude)docs/impl/records'
git ls-files --others --exclude-standard -- . ':(exclude)docs/impl/records'
```

Read each untracked file that the last command lists, and the callers and tests that the change
touches. Then check:

1. **Contract.** Each acceptance gate and each specification promise in the task's scope has code
   and a test that fails without it. Nothing outside the scope boundary changed.
2. **Order and time.** Reordered, late, duplicate and simultaneous input gives the promised result.
3. **Recovery.** Interruption, retry, rerun and rebuild lose nothing and give the same result.
4. **Bad input.** Empty, partial, malformed and oversized data is refused or reported as promised,
   without damage to valid data.
5. **Scale.** No write or read repeats work over the whole history without a declared limit.
6. **Weak tests.** No test passes when the behavior it names is broken.

Run the tests that the change touches. The author has already run `make ci-task`, so do not repeat it.
Test caches written under `DATA_DIR` are not edits.

Skip a check that cannot apply to the change, and say so in one line. Do not report style.

Give each finding a severity, a file and line, the impact, and a reproduction: a command, a short
script or a failing test, with its output.

- `blocker`: the task cannot be accepted, for example a missed gate or lost data.
- `major`: a wrong result, a broken promise or an unusable failure path within the task's scope.
- `minor`: a limited defect that does not break a promise, or a weak test over correct behavior.
  A missing test for an acceptance gate is a `blocker`.

Mark a suspicion that you could not reproduce `unverified`. End with one verdict: `pass` when no
blocker or major finding is open, otherwise `fail`. A review without findings is a valid result;
name the checks and commands that support it.

## Handle the findings

- Reproduce each finding. Fix every `blocker` and `major` finding, starting from a failing
  regression test.
- Fix a `minor` finding, or give it a disposition from the [audit rules](planning-workflow.md#implementation-audits).
- Reject a finding that does not reproduce or lies outside the contract, and record the reason.
  Investigate an `unverified` one before you reject it.
- Run `make ci-task` and the affected acceptance checks again. Send the fixes to the same reviewer, or
  to a new one, for a recheck of those fixes only. Repeat this for findings that stay open or that
  a recheck adds, up to three rechecks.
- If a `blocker` or `major` finding is still open after the third recheck, keep the task open and
  report it to the user.

Record the reviewer model when known, the reviewed revision, the verdict and each finding with its
disposition in the [task record](../impl/records/README.md). Then continue the
[completion transition](planning-workflow.md#completion-transition).

The review covers one task. The [implementation audit](planning-workflow.md#implementation-audits)
still checks the whole group.
