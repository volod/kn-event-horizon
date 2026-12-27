# Task Record Template

## Work contract

Paste the original plan task in a fenced block, or state the scope of the direct request.

## Failure cases

For a planned task that changes code, fill in the
[failure cases](../../guide/planning-workflow.md#failure-cases) before coding. Name the case, the
promised result and its test, or say why the area does not apply. Otherwise remove this section.

- Order and time:
- Recovery:
- Bad input:
- Scale:

## Implementation and decisions

Summarize the change and any material tradeoffs or authorized scope changes.

## Discovered work

Note each defect, idea or question outside the scope boundary when it is found, with its evidence.
Before the task closes, give each one its [outcome](../../guide/planning-workflow.md#discovered-work):
a linked task ID with the [threshold](../../guide/planning-workflow.md#task-threshold) condition it
meets, a register section, a specification change, or why it was dropped. Write `None.`
when nothing was found.

| Note and evidence | Outcome |
| --- | --- |

## Acceptance evidence

Start with `Status: open.` or `Status: accepted.` Record the changed behavior, selected checks, any
extra transaction or recovery case, their results and unresolved gates. For a reused group pass,
identify the tested content. A skip cannot certify a required check. For research, explain how a
negative result meets the declared gate and link the question's section in the
[closed-research register](../future-research.md).

## Task review

Only for a group audit: name the reviewed range, the reviewer model when known and the verdict of the
[group review](../../guide/task-review.md). List each finding, or state that there were none. For any
other task write: Not required, the group audit reviews it.

| ID | Severity | Finding and reproduction | Disposition |
| --- | --- | --- | --- |

## Handoff

Name remaining work and its owning task ID. For planned work, record the before and after task
counts and any registry or dependency changes.
