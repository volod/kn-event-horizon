# Task Record Template

## Work contract

Paste the original plan task in a fenced block, or state the scope of the direct request.

## Failure cases

For a milestone audit, and for a task that changes keys, identity, deletion or the raw archive, fill
in the [failure cases](../../guide/planning-workflow.md#failure-cases) before coding. Name the case,
the promised result and its test, or say why the area does not apply. Keep to the scope boundary of
the task. Otherwise remove this section.

- Order and time:
- Recovery:
- Bad input:
- Scale:

## Implementation and decisions

Summarize the change and any material tradeoffs or authorized scope changes.

## Discovered work

Capture each [finding](../../guide/planning-workflow.md#discovered-work) as you find it. Before
closing, [fix it or plan it](../../guide/planning-workflow.md#fix-it-now-or-plan-it), and start the
last cell with `Fixed`, `False alarm` or the ID of the open task. `make lint-spec-plan` refuses an
accepted record without such an outcome. Name the
[root cause](../../guide/planning-workflow.md#find-the-root-cause) and the other findings that share
it. Write `None.` when nothing was found.

| ID and affected path | Trigger, evidence, expected and observed behavior, impact, root cause | Verified fix and check result or linked task ID and acceptance check |
| --- | --- | --- |

## Acceptance evidence

Start with `Status: open.` or `Status: accepted.` Record the changed behavior, selected checks, any
extra transaction or recovery case, their results, the tests left to the milestone and unresolved
gates. For a reused group pass, identify the tested content. A skip cannot certify a required check.
For research, explain how a negative result meets the declared gate and link the question's section
in the [closed-research register](../future-research.md).

## Task review

Only for a group audit: give the result of the
[direction check](../../guide/planning-workflow.md#direction-check), and name the reviewed range,
the reviewer model when known and the verdict of the [group review](../../guide/task-review.md).
List each finding, or state that there were none. For any other task write: Not required, the group
audit reviews it.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |

## Handoff

Name remaining work and its owning task ID. For planned work, record the before and after task
counts and any registry or dependency changes.
