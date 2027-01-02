# Rechecks of a group audit

## Work contract

The project owner decided on 2027-01-02, when the recheck of
[record 0224](0224-space-elt-space-rows-implementation-audit.md) had failed:

> Please update the rule and allow five recheck for audit tasks. I allow also up to five rechecs for
> this task

Scope: the rule in the [group review guide](../../guide/task-review.md#handle-the-findings). The plan
tools do not read it.

## Implementation and decisions

The guide allowed one recheck. In record 0224 that recheck closed the two findings that it had to check
and found two major defects that one of the fixes had caused. A fix of those could then not be checked
without a decision of the owner, although a recheck of a small fix costs little.

An audit now has at most five rechecks. Each one still goes to the same reviewer and covers only the
fixes of `blocker` and `major` findings. The limit stays, because a capability whose fixes keep failing
needs a design review. After the fifth the audit stays open, and the owner gets a report.

## Discovered work

None.

## Acceptance evidence

Status: accepted. The change is one rule in a guide. `make lint-md` and `make lint-spec-plan` pass.

## Task review

Not required: a documentation rule without code.

## Handoff

None. The plan did not change.
