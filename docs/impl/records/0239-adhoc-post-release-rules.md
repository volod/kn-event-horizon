# Post-release rules

## Work contract

Direct request of the project owner on 2027-01-02, after [record 0238](0238-adhoc-milestone-checks.md):

> after release we want to have full gate for every bug fix or future feature [...] the only
> different scenario is e.g. process of next significant new version development that can live in
> separate release branch in case if current production release will be stable. to not forget such
> post-release specific, please create separate post-release development rules and final pre-release
> tasks that returns back full gate tests and audit for after release development tasks, including
> ad hoc prompts

The quotation has corrected spelling and one omission.

The first version put a note into `AGENTS.md` and a switch with its own control into the plan. The owner
then corrected it (spelling corrected):

> the better approach is to save separate document with instruction how to change development
> process after release and have separate prerelease task to apply this changes. the responsibility
> to apply this tasks belong to person

## Implementation and decisions

- [Post-release development](../../guide/post-release-development.md) is an instruction for the
  owner. It has the steps of the change and the rules to put in place, also for direct requests and
  for the branch of a next version.
- `apply-post-release-process` is one human task at the end of `release-readiness`. An agent
  prepares the changes when the owner starts it.
- `AGENTS.md`, the prompts, the guides that tasks read and the specification do not mention these
  rules. About 300 quick tasks come before the release, and each one would have to decide if they
  apply.
- There is no setting for the phase and no check on GitHub. The owner is responsible for the switch.

## Discovered work

None.

## Acceptance evidence

Status: accepted.

- `make lint-md` and `make lint-spec-plan` pass. The change is prose, so no test ran.
- A search finds the instruction only in the plan task, the records and the page itself.

## Task review

Not required, this is no group audit.

## Handoff

Tasks: 209 before (177 agent, 32 human) and 210 after (177 agent, 33 human). The affected capability
is `release-readiness`, which stays planned.
